"""What `_execute_inner` does once a run has reached its end, on real
Postgres: the run and its chat message are committed together, `done` is sent
after that, then the follow-ups run (agent counters, memory, upload cleanup,
notification, webhook callback, trace export).

The agent loop runs for real with the load-test model (no provider is called).
Skipped unless TEST_PG_URL is set (see test_kb_hybrid_pg).
"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

PG_URL = os.environ.get("TEST_PG_URL")
pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]

ANSWER = "Load-test answer: done."


@pytest.fixture(scope="module")
def migrated():
    backend = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=backend,
                   env={**os.environ, "DATABASE_URL": PG_URL}, check=True, capture_output=True)
    yield


class Ctx:
    def __init__(self, factory: async_sessionmaker, user: Any, agent: Any) -> None:
        self.factory, self.user, self.agent = factory, user, agent
        self.events: list[tuple[str, str, dict]] = []  # (channel, event, data)
        self.calls: list[tuple[str, Any]] = []  # follow-ups, in the order they ran
        self.run_status_at_done: str | None = None

    async def new_run(self, **fields: Any) -> str:
        from app.models.run import Run
        async with self.factory() as db:
            run = Run(agent_id=self.agent.id, user_id=self.user.id, task="hello", **fields)
            db.add(run)
            await db.commit()
            return run.id

    async def get(self, model: Any, id_: str) -> Any:
        async with self.factory() as db:
            return (await db.execute(select(model).where(model.id == id_))).scalar_one()

    async def execute(self, run_id: str, **kw: Any) -> None:
        from app.workers import tasks
        await tasks.agent_run._execute_inner(run_id, object(), **kw)  # events go through the patched _publish

    def run_events(self, run_id: str) -> list[str]:
        return [event for channel, event, _ in self.events if channel == f"run:{run_id}"]

    def follow_ups(self) -> list[str]:
        return [name for name, _ in self.calls]


@pytest_asyncio.fixture()
async def ctx(migrated, monkeypatch):
    from app.config import get_settings
    from app.models.agent import Agent
    from app.models.run import Run
    from app.models.user import User
    from app.workers import tasks

    engine = create_async_engine(PG_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as db:
        user = User(email=f"{uuid.uuid4().hex[:10]}@finish.test", name="u", tier="pro", credits=100,
                    is_active=True, is_verified=True)
        db.add(user)
        await db.flush()
        agent = Agent(user_id=user.id, name="Finisher", system_prompt="s", model_preference="loadtest-fake")
        db.add(agent)
        await db.commit()
    c = Ctx(factory, user, agent)

    settings = get_settings()
    monkeypatch.setattr(settings, "FAKE_LLM_ENABLED", True)
    monkeypatch.setattr(settings, "FAKE_LLM_LATENCY_MS", 0)
    monkeypatch.setattr(settings, "OTEL_EXPORTER_OTLP_ENDPOINT", "")
    monkeypatch.setattr(tasks.infra, "_get_session_factory", lambda: factory)

    async def publish(_conn: Any, channel: str, event: str, data: dict) -> None:
        c.events.append((channel, event, data))
        if event == "done" and channel.startswith("run:"):
            async with factory() as db:  # what a subscriber that refetches on `done` would read
                c.run_status_at_done = (await db.execute(
                    select(Run.status).where(Run.id == channel[4:]))).scalar_one()

    monkeypatch.setattr(tasks.infra, "_publish", publish)

    async def deliver(channel: str, event: str, data: dict) -> None:  # a notification, on commit
        await publish(None, channel, event, data)
    from app.core import notify
    monkeypatch.setattr(notify, "_deliver", deliver)
    monkeypatch.setattr(tasks.store_run_memory_task, "delay", lambda run_id: c.calls.append(("memory", run_id)))
    monkeypatch.setattr(tasks.export_run_trace_task, "delay", lambda run_id: c.calls.append(("trace", run_id)))
    monkeypatch.setattr(tasks.run_finish, "_cleanup_specific_files", lambda paths: c.calls.append(("cleanup", list(paths))))
    try:
        yield c
    finally:
        async with factory() as db:
            await db.execute(delete(User).where(User.id == user.id))
            await db.commit()
        await engine.dispose()


def _wrap(ctx: Ctx, monkeypatch, *names: str) -> None:
    """Record when each follow-up runs, still running it (where _finish_run looks them up)."""
    from app.workers.tasks import run_finish
    for name in names:
        real = getattr(run_finish, name)

        async def recorder(*a: Any, _real: Any = real, _name: str = name, **kw: Any) -> Any:
            ctx.calls.append((_name, None))
            return await _real(*a, **kw)

        monkeypatch.setattr(run_finish, name, recorder)


async def test_successful_run_is_committed_charged_and_followed_up(ctx, monkeypatch):
    from app.models.agent import Agent
    from app.models.credit_transaction import CreditTransaction
    from app.models.notification import Notification
    from app.models.run import Run
    from app.models.user import User
    from app.models import notification_setting
    _wrap(ctx, monkeypatch, "_record_agent_stats", "_send_run_notification", "_send_webhook_callback",
          "_queue_trace_export")
    # As for someone who turned success alerts on (off by default).
    monkeypatch.setitem(notification_setting.DEFAULTS, "on_success", True)
    run_id = await ctx.new_run()
    await ctx.execute(run_id)

    run = await ctx.get(Run, run_id)
    assert (run.status, run.result, run.credits_used, run.model_used) == ("success", ANSWER, 1, "loadtest-fake")
    assert run.completed_at is not None and run.duration_ms is not None and run.resume_state is None
    assert (await ctx.get(User, ctx.user.id)).credits == 99
    async with ctx.factory() as db:
        assert (await db.execute(
            select(CreditTransaction.type).where(CreditTransaction.run_id == run_id))).scalars().all() == ["deduction"]
        notifications = (await db.execute(
            select(Notification.event).where(Notification.run_id == run_id))).scalars().all()
    assert notifications == ["success"]
    assert (await ctx.get(Agent, ctx.agent.id)).total_runs == 1

    # `done` is the last event of the run and is sent after the commit.
    assert ctx.run_events(run_id)[-1] == "done"
    assert ctx.run_status_at_done == "success"
    from app.core import notify
    await notify.settled()
    assert ("user:" + ctx.user.id, "notification") in [(ch, ev) for ch, ev, _ in ctx.events]
    # Follow-ups, in order.
    # Nothing is copied into the agent's memory (retired 2026-10-13).
    assert ctx.follow_ups() == ["_record_agent_stats", "_send_run_notification",
                                "_send_webhook_callback", "_queue_trace_export"]


async def test_chat_turn_is_filled_in_with_the_answer(ctx):
    from app.models.chat import ChatMessage, ChatSession
    run_id = await ctx.new_run()
    async with ctx.factory() as db:
        session = ChatSession(user_id=ctx.user.id, agent_id=ctx.agent.id, title="t")
        db.add(session)
        await db.flush()
        message = ChatMessage(session_id=session.id, sequence=2, role="assistant", content="", run_id=run_id)
        db.add(message)
        await db.commit()
    await ctx.execute(run_id, chat_message_id=message.id)

    message = await ctx.get(ChatMessage, message.id)
    assert (message.content, message.error) == (ANSWER, None)
    assert message.tokens > 0
    assert (await ctx.get(ChatSession, session.id)).message_count == 1
    assert ctx.run_status_at_done == "success"


async def test_failed_run_is_refunded_and_still_followed_up(ctx, monkeypatch):
    from app.core.providers.fake_adapter import FakeAdapter
    from app.models.agent import Agent
    from app.models.chat import ChatMessage, ChatSession
    from app.models.credit_transaction import CreditTransaction
    from app.models.run import Run
    from app.models.user import User

    async def broken(*_a: Any, **_kw: Any) -> None:
        raise RuntimeError("provider exploded")

    monkeypatch.setattr(FakeAdapter, "call", broken)
    _wrap(ctx, monkeypatch, "_record_agent_stats", "_send_run_notification", "_send_webhook_callback",
          "_queue_trace_export")
    run_id = await ctx.new_run()
    async with ctx.factory() as db:
        session = ChatSession(user_id=ctx.user.id, agent_id=ctx.agent.id, title="t")
        db.add(session)
        await db.flush()
        message = ChatMessage(session_id=session.id, sequence=2, role="assistant", content="", run_id=run_id)
        db.add(message)
        await db.commit()
    await ctx.execute(run_id, chat_message_id=message.id)

    run = await ctx.get(Run, run_id)
    assert run.status == "error" and run.error_message and run.completed_at is not None
    assert (await ctx.get(User, ctx.user.id)).credits == 100
    async with ctx.factory() as db:
        assert (await db.execute(
            select(CreditTransaction.type).where(CreditTransaction.run_id == run_id))).scalars().all() == ["refund"]
    message = await ctx.get(ChatMessage, message.id)
    assert message.content == "" and message.error
    agent = await ctx.get(Agent, ctx.agent.id)
    assert agent.total_runs == 1 and float(agent.success_rate) == 0
    assert ctx.run_events(run_id)[-1] == "done" and ctx.run_status_at_done == "error"
    assert ctx.follow_ups() == ["_record_agent_stats", "_send_run_notification", "_send_webhook_callback",
                                "_queue_trace_export"]  # no memory of a failed run


async def test_uploads_of_the_run_are_removed_after_it_ends(ctx):
    run_id = await ctx.new_run(attachments=[
        {"filename": "a.txt", "content_type": "text/plain", "storage_path": "u/r/a.txt"},
        {"filename": "made.png", "content_type": "image/png", "source": "tool"},
    ])
    await ctx.execute(run_id)
    assert ("cleanup", ["u/r/a.txt"]) in ctx.calls


async def test_finished_run_is_not_executed_again(ctx):
    from app.models.user import User
    run_id = await ctx.new_run()
    await ctx.execute(run_id)
    ctx.calls.clear()
    ctx.events.clear()
    await ctx.execute(run_id)

    assert ctx.run_events(run_id) == ["done"] and ctx.calls == []
    assert (await ctx.get(User, ctx.user.id)).credits == 99
