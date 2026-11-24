"""Batch runs on real Postgres: handing out items, recording their runs,
cancelling, stopping, and repairing after a lost task (workers/batch_runner.py),
plus the rules of the API.

Runs are not executed here: a test ends them by setting their status and
calling what the worker calls when a run ends.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

PG_URL = os.environ.get("TEST_PG_URL", "")

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(not PG_URL, reason="needs a real Postgres (TEST_PG_URL)"),
]


@pytest.fixture(scope="module")
def migrated():
    backend = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=backend,
                   env={**os.environ, "DATABASE_URL": PG_URL}, check=True, capture_output=True)
    yield


class World:
    def __init__(self, factory: async_sessionmaker, users: list[Any]) -> None:
        self.factory, self.users = factory, users
        self.user = users[0]
        self.enqueued: list[str] = []  # run ids given to the runs queue
        self.advances: list[str] = []  # batch ids asked to advance
        self.broker_down = False

    def enqueue_run(self, run_id: str) -> None:
        if self.broker_down:
            raise ConnectionError("broker unavailable")
        self.enqueued.append(run_id)

    async def agent(self, name: str = "Agent", user: Any = None, **fields: Any) -> str:
        from app.models.agent import Agent
        async with self.factory() as db:
            agent = Agent(user_id=(user or self.user).id, name=name, system_prompt="s", **fields)
            db.add(agent)
            await db.commit()
            return agent.id

    async def batch(self, tasks: int, concurrency: int = 3, agent_id: str | None = None, user: Any = None) -> str:
        from app.models.batch_run import BatchRun, BatchRunItem
        agent_id = agent_id or await self.agent(user=user)
        async with self.factory() as db:
            batch = BatchRun(agent_id=agent_id, user_id=(user or self.user).id, total_count=tasks,
                             concurrency=concurrency)
            db.add(batch)
            await db.flush()
            db.add_all([BatchRunItem(batch_id=batch.id, position=i, task=f"task {i}") for i in range(tasks)])
            await db.commit()
            return batch.id

    async def get(self, batch_id: str) -> Any:
        from app.models.batch_run import BatchRun
        async with self.factory() as db:
            return (await db.execute(select(BatchRun).where(BatchRun.id == batch_id))).scalar_one()

    async def items(self, batch_id: str) -> list[Any]:
        from app.models.batch_run import BatchRunItem
        async with self.factory() as db:
            return list((await db.execute(
                select(BatchRunItem).where(BatchRunItem.batch_id == batch_id)
                .order_by(BatchRunItem.position))).scalars())

    async def statuses(self, batch_id: str) -> list[str]:
        return [i.status for i in await self.items(batch_id)]

    async def end(self, run_id: str, status: str = "success", error: str | None = None, *, tell: bool = True,
                  result: str | None = "ok", output: Any = None) -> None:
        """The run ends; with tell=False its worker died before telling the batch."""
        from app.models.run import Run
        from app.workers import batch_runner
        async with self.factory() as db:
            await db.execute(update(Run).where(Run.id == run_id).values(
                status=status, result=result if status == "success" else None, error_message=error, output=output))
            await db.commit()
        if tell:
            await batch_runner.on_run_ended(run_id)

    async def run_everything(self, batch_id: str) -> None:
        """Play the worker: advance, end what was enqueued, until nothing moves."""
        from app.workers import batch_runner
        done = 0
        while True:
            await batch_runner.advance(batch_id)
            fresh = self.enqueued[done:]
            if not fresh:
                return
            for run_id in fresh:
                await self.end(run_id)
            done += len(fresh)

    async def notifications(self, event: str) -> int:
        from app.models.notification import Notification
        async with self.factory() as db:
            return (await db.execute(select(func.count()).select_from(Notification).where(
                Notification.user_id == self.user.id, Notification.event == event))).scalar_one()

    async def runs_of(self, batch_id: str) -> int:
        from app.models.run import Run
        async with self.factory() as db:
            return (await db.execute(
                select(func.count()).select_from(Run).where(Run.batch_id == batch_id))).scalar_one()


@pytest_asyncio.fixture()
async def w(migrated, monkeypatch):
    from app.models.user import User
    from app.workers import batch_runner, tasks

    engine = create_async_engine(PG_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as db:
        users = [User(email=f"{uuid.uuid4().hex[:10]}@batch.test", name=f"u{i}", tier="pro", credits=1000,
                      is_active=True, is_verified=True) for i in range(2)]
        db.add_all(users)
        await db.commit()
    world = World(factory, users)

    async def quiet(*_a: Any, **_kw: Any) -> None:
        return None

    monkeypatch.setattr(tasks.infra, "_get_session_factory", lambda: factory)
    monkeypatch.setattr(tasks.run_agent_task, "delay", world.enqueue_run)
    monkeypatch.setattr(tasks.advance_batch_task, "delay", world.advances.append)
    monkeypatch.setattr(batch_runner, "_announce", quiet)  # the live bell needs Redis
    try:
        yield world
    finally:
        async with factory() as db:
            await db.execute(delete(User).where(User.id.in_([u.id for u in users])))  # cascades
            await db.commit()
        await engine.dispose()


# ── Handing out items ────────────────────────────────────────


async def test_a_batch_hands_out_only_as_many_tasks_as_may_run_at_once(w):
    from app.workers import batch_runner
    batch_id = await w.batch(tasks=8, concurrency=3)

    assert await batch_runner.advance(batch_id) == 3
    assert await w.statuses(batch_id) == ["running"] * 3 + ["pending"] * 5
    assert (await w.get(batch_id)).status == "running"
    # The runs queue never holds more of a batch than that, however often it is advanced.
    assert await batch_runner.advance(batch_id) == 0 and len(w.enqueued) == 3

    items = await w.items(batch_id)
    assert w.enqueued == [batch_runner.run_id_of(i.id, 0) for i in items[:3]]  # in order, ids fixed by the item


async def test_each_finished_task_pulls_the_next_until_the_batch_is_done(w):
    from app.workers import batch_runner
    batch_id = await w.batch(tasks=7, concurrency=2)
    await batch_runner.advance(batch_id)
    await w.end(w.enqueued[0])
    assert w.advances == [batch_id]  # the end of a run asks for the next task

    await w.run_everything(batch_id)
    batch = await w.get(batch_id)
    assert (batch.status, batch.completed_count, batch.failed_count) == ("completed", 7, 0)
    assert batch.completed_at is not None and await w.statuses(batch_id) == ["success"] * 7
    assert len(w.enqueued) == 7 and await w.runs_of(batch_id) == 7
    assert await w.notifications("batch_complete") == 1  # one notice for the batch


async def test_advancing_from_many_places_at_once_never_runs_a_task_twice(w):
    from app.workers import batch_runner
    batch_id = await w.batch(tasks=10, concurrency=4)
    handed = await asyncio.gather(*[batch_runner.advance(batch_id) for _ in range(8)])
    assert sum(handed) == 4 and len(set(w.enqueued)) == 4 and await w.runs_of(batch_id) == 4
    assert (await w.statuses(batch_id)).count("running") == 4


async def test_an_ended_run_is_counted_once(w):
    from app.workers import batch_runner
    batch_id = await w.batch(tasks=3, concurrency=3)
    await batch_runner.advance(batch_id)
    await w.end(w.enqueued[0])
    await batch_runner.on_run_ended(w.enqueued[0])  # the hook and the sweep both saw it
    await w.end(w.enqueued[1], "error", "model down")
    await batch_runner.on_run_ended(w.enqueued[1])
    batch = await w.get(batch_id)
    assert (batch.completed_count, batch.failed_count) == (1, 1)
    [_ok, failed, _running] = await w.items(batch_id)
    assert (failed.status, failed.error) == ("error", "model down")
    # A run that isn't part of a batch, or hasn't ended, is nobody's business here.
    await batch_runner.on_run_ended(w.enqueued[2])
    await batch_runner.on_run_ended(str(uuid.uuid4()))
    assert (await w.get(batch_id)).completed_count == 1


async def test_a_batch_shares_the_plan_limit_of_concurrent_runs(w):
    from app.models.run import Run
    from app.workers import batch_runner
    agent_id = await w.agent()
    async with w.factory() as db:  # the owner already has 9 of Pro's 10 concurrent runs going
        db.add_all([Run(agent_id=agent_id, user_id=w.user.id, task="x", status="running") for _ in range(9)])
        await db.commit()
    batch_id = await w.batch(tasks=5, concurrency=5, agent_id=agent_id)
    assert await batch_runner.advance(batch_id) == 1
    # Above what the plan lets a batch hold, the batch's own setting is cut down.
    other = await w.batch(tasks=9, concurrency=9, user=w.users[1])
    assert await batch_runner.advance(other) == batch_runner.MAX_CONCURRENCY["pro"]


# ── Cancelling and stopping ──────────────────────────────────


async def test_a_batch_out_of_credits_stops_instead_of_failing_every_task(w):
    from app.workers import batch_runner
    batch_id = await w.batch(tasks=6, concurrency=2)
    await batch_runner.advance(batch_id)
    await w.end(w.enqueued[0], "error", "INSUFFICIENT_CREDITS: Need 1 credits for gemini")
    batch = await w.get(batch_id)
    assert (batch.status, batch.stop_reason, batch.failed_count) == ("stopped", "insufficient_credits", 1)
    # Nothing more is handed out; what was running finishes and is counted.
    assert await batch_runner.advance(batch_id) == 0
    await w.end(w.enqueued[1])
    assert await w.statuses(batch_id) == ["error", "success", "pending", "pending", "pending", "pending"]
    assert len(w.enqueued) == 2 and await w.notifications("batch_stopped") == 1
    assert await w.notifications("batch_complete") == 0


async def test_a_batch_whose_agent_is_gone_stops(w):
    from app.models.agent import Agent
    from app.workers import batch_runner
    batch_id = await w.batch(tasks=3)
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.user_id == w.user.id).values(is_active=False))
        await db.commit()
    assert await batch_runner.advance(batch_id) == 0
    batch = await w.get(batch_id)
    assert (batch.status, batch.stop_reason) == ("stopped", "agent_unavailable") and w.enqueued == []


# ── After a lost task or a dead worker ───────────────────────


async def test_the_sweep_records_runs_that_ended_unnoticed_and_moves_the_batch_on(w):
    from app.workers import batch_runner
    batch_id = await w.batch(tasks=4, concurrency=2)
    await batch_runner.advance(batch_id)
    await w.end(w.enqueued[0], tell=False)  # its worker died right after the run ended
    await w.end(w.enqueued[1], "timeout", "Run orphaned (worker ended)", tell=False)  # the reaper ended this one
    assert (await w.get(batch_id)).completed_count == 0

    assert await batch_runner.sweep() == 2
    batch = await w.get(batch_id)
    assert (batch.completed_count, batch.failed_count) == (1, 1)
    assert await w.statuses(batch_id) == ["success", "timeout", "running", "running"] and len(w.enqueued) == 4


async def test_the_sweep_advances_a_batch_whose_first_task_was_never_sent(w):
    from app.workers import batch_runner
    batch_id = await w.batch(tasks=2)  # created, but the task that hands out its items was lost
    await batch_runner.sweep()
    assert await w.statuses(batch_id) == ["running", "running"] and (await w.get(batch_id)).status == "running"


async def test_the_sweep_fails_a_task_whose_run_no_longer_exists(w):
    from app.models.run import Run
    from app.workers import batch_runner
    batch_id = await w.batch(tasks=1)
    await batch_runner.advance(batch_id)
    async with w.factory() as db:
        await db.execute(delete(Run).where(Run.id == w.enqueued[0]))  # item.run_id becomes NULL
        await db.commit()
    await batch_runner.sweep()
    batch = await w.get(batch_id)
    [item] = await w.items(batch_id)
    assert (batch.status, batch.failed_count, item.status) == ("completed", 1, "error")


async def test_tasks_the_queue_would_not_take_are_handed_out_again_as_the_same_runs(w):
    from app.workers import batch_runner
    batch_id = await w.batch(tasks=2, concurrency=2)
    w.broker_down = True
    assert await batch_runner.advance(batch_id) == 0
    assert await w.statuses(batch_id) == ["pending", "pending"] and await w.runs_of(batch_id) == 2
    w.broker_down = False
    assert await batch_runner.advance(batch_id) == 2
    assert await w.runs_of(batch_id) == 2 and len(set(w.enqueued)) == 2  # no second run for a task


async def test_a_run_tells_its_batch_when_it_ends(w, monkeypatch):
    from app.workers import batch_runner, tasks
    batch_id = await w.batch(tasks=1)
    await batch_runner.advance(batch_id)
    run_id = w.enqueued[0]

    async def get_redis() -> None:
        return None

    async def the_run(rid: str, *_a: Any, **_kw: Any) -> None:
        await w.end(rid, tell=False)

    monkeypatch.setattr(tasks.infra, "_get_redis", get_redis)
    monkeypatch.setattr(tasks.agent_run, "_execute_inner", the_run)
    await tasks.agent_run._execute(run_id)  # what the run_agent task does
    assert await w.statuses(batch_id) == ["success"] and w.advances == [batch_id]

    # A run that crashes still tells its batch what became of it (here: nothing yet).
    async def crash(rid: str, *_a: Any, **_kw: Any) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(tasks.agent_run, "_execute_inner", crash)
    with pytest.raises(RuntimeError):
        await tasks.agent_run._execute(run_id)


# ── The API ──────────────────────────────────────────────────


@pytest_asyncio.fixture()
async def api(w, monkeypatch):
    from app import create_app
    from app.api.deps import get_current_user, get_current_user_or_api_key
    from app.api.v1 import batch_runs
    from app.core.database import get_db

    current = {"user": w.users[0]}

    async def _get_db():
        async with w.factory() as db:
            yield db

    async def no_limit(*_a: Any, **_kw: Any) -> None:  # needs Redis
        return None

    monkeypatch.setattr(batch_runs, "check_rate_limit", no_limit)
    app = create_app()
    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[get_current_user] = lambda: current["user"]
    app.dependency_overrides[get_current_user_or_api_key] = lambda: current["user"]  # routes taking API keys
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        client.as_user = lambda i: current.__setitem__("user", w.users[i])  # type: ignore[attr-defined]
        yield client


async def test_creating_a_batch_hands_it_to_the_dispatcher(w, api):
    agent_id = await w.agent()
    r = await api.post(f"/api/v1/agents/{agent_id}/batch-runs", json={"tasks": ["a", "b", " "], "concurrency": 2})
    assert r.status_code == 201, r.text
    batch = r.json()["data"]
    assert (batch["status"], batch["total_count"], batch["concurrency"]) == ("pending", 2, 2)
    assert w.advances == [batch["id"]] and w.enqueued == []  # no run is queued by the request itself


async def test_batch_rules(w, api):
    from app.models.user import User
    agent_id = await w.agent()
    base = f"/api/v1/agents/{agent_id}/batch-runs"

    r = await api.post(base, json={"tasks": ["a"], "concurrency": 6})  # Pro: up to 5 at a time
    assert r.status_code == 400 and r.json()["detail"]["code"] == "CONCURRENCY_TOO_HIGH"
    assert (await api.post(base, json={"tasks": ["a"], "concurrency": 11})).status_code == 422
    assert (await api.post(base, json={"tasks": ["a"] * 2001})).status_code == 422
    assert (await api.post(base, json={"tasks": ["x" * 10001]})).status_code == 422

    # A batch runs unattended: not an agent that waits for a person.
    gated = await w.agent("Gated", approval_config={"enabled": True, "tools": ["email_send"], "timeout_seconds": 300})
    r = await api.post(f"/api/v1/agents/{gated}/batch-runs", json={"tasks": ["a"]})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "BATCH_NEEDS_NO_APPROVAL"
    writer = await w.agent("Writer")
    stepped = await w.agent("Stepped", pipeline=[
        {"step_number": 1, "step_type": "agent", "agent_id": writer, "task_template": "{{input}}"},
        {"step_number": 2, "step_type": "approval", "approval": {"message_template": "ok?"}}])
    r = await api.post(f"/api/v1/agents/{stepped}/batch-runs", json={"tasks": ["a"]})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "BATCH_NEEDS_NO_APPROVAL"

    # Two batches going per account.
    assert (await api.post(base, json={"tasks": ["a"]})).status_code == 201
    assert (await api.post(base, json={"tasks": ["a"]})).status_code == 201
    r = await api.post(base, json={"tasks": ["a"]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "TOO_MANY_BATCHES"

    # Someone else can't start a batch of this agent; the Free plan has no batches.
    api.as_user(1)
    assert (await api.post(base, json={"tasks": ["a"]})).status_code == 404
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[1].id).values(tier="free"))
        await db.commit()
    w.users[1].tier = "free"
    own = await w.agent(user=w.users[1])
    assert (await api.post(f"/api/v1/agents/{own}/batch-runs", json={"tasks": ["a"]})).status_code == 403


async def test_cancelling_leaves_running_tasks_to_finish_and_runs_no_cancelled_one(w, api):
    from app.workers import batch_runner
    batch_id = await w.batch(tasks=6, concurrency=2)
    await batch_runner.advance(batch_id)

    api.as_user(1)
    assert (await api.post(f"/api/v1/batch-runs/{batch_id}/cancel")).status_code == 404  # not theirs
    api.as_user(0)
    r = await api.post(f"/api/v1/batch-runs/{batch_id}/cancel")
    assert r.status_code == 200, r.text
    cancelled = r.json()["data"]
    assert (cancelled["status"], cancelled["cancelled_count"], cancelled["completed_at"]) == ("cancelled", 4, None)

    # Nothing cancelled is handed out afterwards — from the hook, an advance, or the sweep.
    await w.end(w.enqueued[0])
    await batch_runner.advance(batch_id)
    await batch_runner.sweep()
    assert len(w.enqueued) == 2
    await w.end(w.enqueued[1], "error", "boom")
    await batch_runner.advance(batch_id)

    batch = await w.get(batch_id)
    assert (batch.status, batch.completed_count, batch.failed_count, batch.cancelled_count) == ("cancelled", 1, 1, 4)
    assert batch.completed_count + batch.failed_count + batch.cancelled_count == batch.total_count
    assert batch.completed_at is not None  # closed once its last running task ended
    assert await w.statuses(batch_id) == ["success", "error"] + ["cancelled"] * 4
    assert (await api.post(f"/api/v1/batch-runs/{batch_id}/cancel")).status_code == 400

    # A batch with nothing running is closed at once.
    idle = await w.batch(tasks=2)
    r = await api.post(f"/api/v1/batch-runs/{idle}/cancel")
    assert r.json()["data"]["completed_at"] is not None and await w.statuses(idle) == ["cancelled", "cancelled"]


async def test_a_large_batch_never_has_more_tasks_under_way_than_its_setting(w):
    from app.workers import batch_runner
    batch_id = await w.batch(tasks=60, concurrency=5)
    done = 0
    most = 0
    while True:
        await batch_runner.advance(batch_id)
        most = max(most, (await w.statuses(batch_id)).count("running"))
        fresh = w.enqueued[done:]
        if not fresh:
            break
        await w.end(fresh[0])  # one finishes; the others are still under way
        done += 1
    batch = await w.get(batch_id)
    assert most == 5 and (batch.status, batch.completed_count) == ("completed", 60) and len(set(w.enqueued)) == 60


# ── Credits: estimate, stop, resume, retry ───────────────────


@pytest.fixture()
def priced(monkeypatch):
    """Model prices without the models table: 'auto' costs 2, 'opus' 5."""
    from app.api.v1 import batch_runs
    from app.core import run_cost

    async def no_models(_db: Any) -> dict:
        return {}

    monkeypatch.setattr(batch_runs, "get_models", no_models)
    monkeypatch.setattr(run_cost, "select_model", lambda tier, preference, task, db_models=None: preference)
    monkeypatch.setattr(run_cost, "get_provider", lambda model, db_models=None: "anthropic")
    monkeypatch.setattr(run_cost, "get_credit_cost", lambda model, db_models=None: 5 if model == "opus" else 2)


async def _set_credits(w: World, credits: int) -> None:
    from app.models.user import User
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.user.id).values(credits=credits))
        await db.commit()
    w.user.credits = credits


async def test_the_estimate_of_an_agent_with_steps_is_what_its_steps_cost(w, api, priced):
    from app.models.user_api_key import UserApiKey
    plain = await w.agent("Plain", model_preference="auto")
    big = await w.agent("Big", model_preference="opus")
    stepped = await w.agent("Stepped", pipeline=[
        {"step_number": 1, "step_type": "agent", "agent_id": plain, "task_template": "{{input}}"},
        {"step_number": 2, "step_type": "parallel", "branches": [
            {"agent_id": big, "task_template": "a"}, {"agent_id": plain, "task_template": "b"}]}])

    async def estimate(agent_id: str) -> dict:
        r = await api.post(f"/api/v1/agents/{agent_id}/batch-runs/estimate", json={"tasks": ["a", "b", "c"]})
        assert r.status_code == 200, r.text
        return r.json()["data"]

    # A single-step agent's rows: 0.1 + their model use ($0.0069 guessed at the
    # unknown model's $3 / $15 → 0.69) — three come to 2.37: the next whole credit.
    est = await estimate(plain)
    assert (est["credits_per_row"], est["total_credits"], est["row_credits"]) == (pytest.approx(0.79), 3, 0.1)
    steps = await estimate(stepped)
    assert steps["row_credits"] is None  # its steps are runs of their own, priced as ever
    assert (steps["credit_cost_per_task"], steps["total_credits"], steps["model"]) == (9, 27, "steps")

    # The check before a batch starts uses the same number.
    await _set_credits(w, 26)
    r = await api.post(f"/api/v1/agents/{stepped}/batch-runs", json={"tasks": ["a", "b", "c"]})
    assert r.status_code == 402 and "27 credits" in r.json()["detail"]["message"]
    await _set_credits(w, 27)
    assert (await api.post(f"/api/v1/agents/{stepped}/batch-runs", json={"tasks": ["a", "b", "c"]})).status_code == 201

    # With the owner's own key for that provider, a run costs no credits.
    async with w.factory() as db:
        db.add(UserApiKey(user_id=w.user.id, provider="anthropic", encrypted_key="x", is_active=True))
        await db.commit()
    assert (await estimate(stepped))["total_credits"] == 0 and (await estimate(stepped))["has_byok"] is True


async def test_a_stopped_batch_resumes_with_the_tasks_it_still_has(w, api, priced):
    from app.workers import batch_runner
    batch_id = await w.batch(tasks=5, concurrency=1)
    await batch_runner.advance(batch_id)
    await w.end(w.enqueued[0], "error", "INSUFFICIENT_CREDITS: Need 2 credits")
    assert (await w.get(batch_id)).status == "stopped"

    api.as_user(1)
    assert (await api.post(f"/api/v1/batch-runs/{batch_id}/resume")).status_code == 404
    api.as_user(0)
    await _set_credits(w, 3)  # four rows pending at about 0.79 credits each
    r = await api.post(f"/api/v1/batch-runs/{batch_id}/resume")
    assert r.status_code == 402 and "about 4 credits for 4 rows" in r.json()["detail"]["message"]
    assert (await w.get(batch_id)).status == "stopped"
    await _set_credits(w, 4)
    r = await api.post(f"/api/v1/batch-runs/{batch_id}/resume")
    assert r.status_code == 200 and (r.json()["data"]["status"], r.json()["data"]["stop_reason"]) == ("running", None)
    assert w.advances[-1] == batch_id

    await w.run_everything(batch_id)
    batch = await w.get(batch_id)
    assert (batch.status, batch.completed_count, batch.failed_count) == ("completed", 4, 1)
    assert (await api.post(f"/api/v1/batch-runs/{batch_id}/resume")).status_code == 400  # not stopped


async def test_retrying_runs_only_the_failed_tasks_as_new_runs(w, api, priced):
    from app.workers import batch_runner
    batch_id = await w.batch(tasks=4, concurrency=4)
    await batch_runner.advance(batch_id)
    first = list(w.enqueued)
    r = await api.post(f"/api/v1/batch-runs/{batch_id}/retry")
    assert r.status_code == 400 and r.json()["detail"]["code"] == "BATCH_NOT_FINISHED"
    await w.end(first[0])
    await w.end(first[1], "error", "model down")
    await w.end(first[2], "timeout", "Task exceeded time limit")
    await w.end(first[3])
    await batch_runner.advance(batch_id)
    assert (await w.get(batch_id)).status == "completed"

    await _set_credits(w, 1)  # two rows at about 0.79 credits
    assert (await api.post(f"/api/v1/batch-runs/{batch_id}/retry")).status_code == 402
    await _set_credits(w, 2)
    r = await api.post(f"/api/v1/batch-runs/{batch_id}/retry")
    assert r.status_code == 200, r.text
    again = r.json()["data"]
    assert (again["status"], again["failed_count"], again["completed_count"], again["completed_at"]) == ("running", 0, 2, None)
    assert await w.statuses(batch_id) == ["success", "pending", "pending", "success"]

    await batch_runner.advance(batch_id)
    retried = w.enqueued[4:]
    assert len(retried) == 2 and not set(retried) & set(first)  # new runs; the first ones stay in the history
    assert await w.runs_of(batch_id) == 6
    for run_id in retried:
        await w.end(run_id)
    await batch_runner.advance(batch_id)
    batch = await w.get(batch_id)
    assert (batch.status, batch.completed_count, batch.failed_count) == ("completed", 4, 0)
    r = await api.post(f"/api/v1/batch-runs/{batch_id}/retry")
    assert r.status_code == 400 and r.json()["detail"]["code"] == "NOTHING_TO_RETRY"
    # A late word from a first run changes nothing: its item has moved on.
    await batch_runner.on_run_ended(first[1])
    assert (await w.get(batch_id)).failed_count == 0


# ── A batch from a table; reading and exporting results ──────


async def test_a_batch_from_a_table_makes_one_task_per_row(w, api, priced):
    agent_id = await w.agent()
    base = f"/api/v1/agents/{agent_id}/batch-runs"
    table = {"template": "Describe {{name}} for {{audience}}.", "columns": ["name", "audience"],
             "rows": [["Lamp", "students"], ["Desk", "{{name}} fans"]]}
    r = await api.post(base, json=table)
    assert r.status_code == 201, r.text
    batch = r.json()["data"]
    assert (batch["total_count"], batch["columns"], batch["task_template"]) == (
        2, ["name", "audience"], "Describe {{name}} for {{audience}}.")
    items = await w.items(batch["id"])
    assert [i.task for i in items] == ["Describe Lamp for students.", "Describe Desk for {{name}} fans."]
    assert items[0].data == {"name": "Lamp", "audience": "students"}

    for broken, says in (
        ({**table, "template": "Describe {{nam}}"}, "{{nam}}, which is not a column"),
        ({**table, "rows": [["only one"]]}, "Row 1 has 1 values"),
        ({**table, "tasks": ["both ways"]}, None),
        ({"template": "{{a}}", "columns": ["a"]}, None),
    ):
        r = await api.post(base, json=broken)
        assert r.status_code == 422, r.text
        if says:
            assert r.json()["detail"]["code"] == "INVALID_BATCH_TABLE" and says in r.json()["detail"]["message"]
    assert len((await api.get(f"/api/v1/batch-runs?agent_id={agent_id}")).json()["data"]) == 1  # nothing half-made


async def test_items_come_a_page_at_a_time_with_a_preview_of_each_result(w, api):
    from app.models.run import Run
    from app.workers import batch_runner
    batch_id = await w.batch(tasks=5, concurrency=5)
    await batch_runner.advance(batch_id)
    for n, run_id in enumerate(w.enqueued):
        await w.end(run_id, "success" if n != 3 else "error", None if n != 3 else "boom")
    async with w.factory() as db:
        await db.execute(update(Run).where(Run.id == w.enqueued[0]).values(result="r" * 2000))
        # A structured answer: its fields for the results table, each value cut like the result.
        await db.execute(update(Run).where(Run.id == w.enqueued[1]).values(
            output={"name": "Mai Tran", "notes": "n" * 900, "score": 4.5, "tags": ["a", "b"], "phone": None}))
        await db.execute(update(Run).where(Run.id == w.enqueued[3]).values(output={"name": "not this attempt's"}))
        await db.commit()

    first = (await api.get(f"/api/v1/batch-runs/{batch_id}/items?limit=2")).json()
    assert [i["position"] for i in first["data"]] == [0, 1] and first["meta"]["next_after"] == 1
    assert len(first["data"][0]["result"]) == 300 and first["data"][0]["output"] is None
    shown = first["data"][1]["output"]
    assert shown["name"] == "Mai Tran" and len(shown["notes"]) == 300 and shown["score"] == 4.5
    assert shown["tags"] == '["a", "b"]' and shown["phone"] is None
    rest = (await api.get(f"/api/v1/batch-runs/{batch_id}/items?limit=10&after=1")).json()
    assert [i["position"] for i in rest["data"]] == [2, 3, 4] and rest["meta"]["next_after"] is None
    failed = (await api.get(f"/api/v1/batch-runs/{batch_id}/items?status=error")).json()["data"]
    assert [(i["position"], i["error"], i["result"], i["output"]) for i in failed] == [(3, "boom", None, None)]
    assert (await api.get(f"/api/v1/batch-runs/{batch_id}/items?status=nonsense")).status_code == 422
    api.as_user(1)
    assert (await api.get(f"/api/v1/batch-runs/{batch_id}/items")).status_code == 404


async def test_export_writes_rows_results_and_structured_fields_safely(w, api, priced, monkeypatch):
    import csv
    import io
    import json

    from app.api.v1 import batch_runs
    from app.models.run import Run
    from app.workers import batch_runner
    monkeypatch.setattr(batch_runs, "_export_session", lambda: w.factory())
    monkeypatch.setattr(batch_runs, "_EXPORT_PAGE", 2)  # more than one page
    agent_id = await w.agent(output_schema={"type": "object", "properties": {
        "title": {"type": "string"}, "tags": {"type": "array", "items": {"type": "string"}}}})
    r = await api.post(f"/api/v1/agents/{agent_id}/batch-runs", json={
        "template": "Write about {{product}}", "columns": ["product", "note"],
        "rows": [["Lamp", "=1+1"], ["Desk, large", "ok"], ["Chair", "ok"]], "concurrency": 3})
    batch_id = r.json()["data"]["id"]
    await batch_runner.advance(batch_id)
    await w.end(w.enqueued[0])
    await w.end(w.enqueued[1], "error", "model down")
    async with w.factory() as db:
        await db.execute(update(Run).where(Run.id == w.enqueued[0]).values(
            result='=cmd|"/C calc"!A0', output={"title": "+Lamp", "tags": ["a", "b"]}))
        await db.commit()

    r = await api.get(f"/api/v1/batch-runs/{batch_id}/export?format=csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.headers["content-disposition"] == f'attachment; filename="batch-{batch_id[:8]}.csv"'
    assert r.text.startswith("\ufeff")
    rows = list(csv.reader(io.StringIO(r.text.lstrip("\ufeff"))))
    assert rows[0] == ["product", "note", "status", "result", "output.tags", "output.title", "error"]
    # Formulas — in the row someone supplied, in what the model wrote, in a structured field — are text.
    assert rows[1] == ["Lamp", "'=1+1", "success", "'=cmd|\"/C calc\"!A0", '["a", "b"]', "'+Lamp", ""]
    assert rows[2] == ["Desk, large", "ok", "error", "", "", "", "model down"]
    assert rows[3][:3] == ["Chair", "ok", "running"] and len(rows) == 4

    r = await api.get(f"/api/v1/batch-runs/{batch_id}/export?format=json")
    data = json.loads(r.text)
    assert (data["batch_id"], data["total"], len(data["items"])) == (batch_id, 3, 3)
    assert data["items"][0]["data"] == {"product": "Lamp", "note": "=1+1"} and data["items"][0]["output"]["tags"] == ["a", "b"]

    api.as_user(1)
    for fmt in ("csv", "json"):
        assert (await api.get(f"/api/v1/batch-runs/{batch_id}/export?format={fmt}")).status_code == 404
    api.as_user(0)
    assert (await api.get(f"/api/v1/batch-runs/{batch_id}/export?format=xlsx")).status_code == 422


async def test_deleting_a_batch_removes_its_rows_and_keeps_its_runs(w, api):
    from app.models.batch_run import BatchRunItem
    from app.models.run import Run
    from app.workers import batch_runner
    batch_id = await w.batch(tasks=2, concurrency=1)
    await batch_runner.advance(batch_id)
    r = await api.delete(f"/api/v1/batch-runs/{batch_id}")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "BATCH_STILL_RUNNING"
    await w.run_everything(batch_id)

    api.as_user(1)
    assert (await api.delete(f"/api/v1/batch-runs/{batch_id}")).status_code == 404
    api.as_user(0)
    assert (await api.delete(f"/api/v1/batch-runs/{batch_id}")).status_code == 204
    async with w.factory() as db:
        items = (await db.execute(select(func.count()).select_from(BatchRunItem).where(
            BatchRunItem.batch_id == batch_id))).scalar_one()
        runs = (await db.execute(select(Run.batch_id).where(Run.id.in_(w.enqueued)))).scalars().all()
    assert items == 0 and runs == [None, None]  # the runs stay in the history, no longer tied to a batch
    assert (await api.get(f"/api/v1/batch-runs/{batch_id}")).status_code == 404


async def test_rows_with_nothing_in_their_answer_are_kept_apart(w, api, monkeypatch):
    # Seen live: rows that aren't a contact come back {"name": "", …null} — done,
    # but nothing found. They're counted, filtered and marked in the CSV.
    from app.api.v1 import batch_runs
    from app.workers import batch_runner
    monkeypatch.setattr(batch_runs, "_export_session", lambda: w.factory())
    batch_id = await w.batch(tasks=4, concurrency=4)
    await batch_runner.advance(batch_id)
    found = {"name": "Mai Tran", "email": None}
    blank = {"name": "", "email": None, "phone": None, "tags": []}
    for run_id, (result, output) in zip(w.enqueued, [
            ('{"name": "Mai Tran"}', found), ('{"name": ""}', blank), ("   ", None), ("Done.", None)]):
        await w.end(run_id, "success", result=result, output=output)
    batch = (await api.get(f"/api/v1/batch-runs/{batch_id}")).json()["data"]
    assert (batch["completed_count"], batch["empty_count"]) == (4, 2)
    items = (await api.get(f"/api/v1/batch-runs/{batch_id}/items")).json()["data"]
    assert [i["empty"] for i in items] == [False, True, True, False]
    empty = (await api.get(f"/api/v1/batch-runs/{batch_id}/items?status=empty")).json()["data"]
    assert [i["position"] for i in empty] == [1, 2]
    csv_text = (await api.get(f"/api/v1/batch-runs/{batch_id}/export?format=csv")).text
    assert [line.split(",")[1] for line in csv_text.strip().splitlines()[1:]] == [
        "success", "nothing found", "nothing found", "success"]


def test_what_counts_as_nothing_found():
    from app.workers.batch_runner import nothing_found
    assert nothing_found(None, {"name": "", "email": None, "list": [], "obj": {}})
    assert nothing_found("  \n ", None) and nothing_found(None, None)
    assert not nothing_found(None, {"name": "", "count": 0})  # 0 is an answer
    assert not nothing_found(None, {"ok": False})
    assert not nothing_found("Nothing to report.", None)  # words are an answer
    assert not nothing_found("x", {})  # an empty object: judged by the text


async def test_empty_rows_are_kept_as_skipped_and_never_run(w, api, priced, monkeypatch):
    # The table you get back lines up with yours: an empty row stays, marked skipped.
    from app.api.v1 import batch_runs
    from app.workers import batch_runner
    monkeypatch.setattr(batch_runs, "_export_session", lambda: w.factory())
    agent_id = await w.agent()
    r = await api.post(f"/api/v1/agents/{agent_id}/batch-runs", json={
        "template": "Extract the contact from: {{signature}}", "columns": ["company", "signature"],
        "rows": [["Lumen", "Mai Tran, mai@lumen.io"], ["Empty Co", ""], ["NA Corp", "n/a"], ["Saigon", "Linh Pham"]],
        "concurrency": 3})
    assert r.status_code == 201, r.text
    batch = r.json()["data"]
    assert (batch["total_count"], batch["skipped_count"]) == (4, 2)
    await batch_runner.advance(batch["id"])
    assert len(w.enqueued) == 2  # only the two rows with something in them
    for run_id in w.enqueued:
        await w.end(run_id, "success")
    await batch_runner.advance(batch["id"])
    batch = (await api.get(f"/api/v1/batch-runs/{batch['id']}")).json()["data"]
    assert (batch["status"], batch["completed_count"]) == ("completed", 2)
    items = (await api.get(f"/api/v1/batch-runs/{batch['id']}/items")).json()["data"]
    assert [(i["position"], i["status"]) for i in items] == [(0, "success"), (1, "skipped"), (2, "skipped"), (3, "success")]
    skipped = (await api.get(f"/api/v1/batch-runs/{batch['id']}/items?status=skipped")).json()["data"]
    assert [i["data"]["company"] for i in skipped] == ["Empty Co", "NA Corp"]
    import csv
    import io
    lines = list(csv.reader(io.StringIO((await api.get(f"/api/v1/batch-runs/{batch['id']}/export?format=csv")).text)))
    assert [line[0] for line in lines[1:]] == ["Lumen", "Empty Co", "NA Corp", "Saigon"]
    assert [line[2] for line in lines[1:]] == ["success", "skipped", "skipped", "success"]

    # A table that is empty everywhere is refused, with the reason.
    r = await api.post(f"/api/v1/agents/{agent_id}/batch-runs", json={
        "template": "{{signature}}", "columns": ["signature"], "rows": [[""], ["-"]]})
    assert r.status_code == 422 and "Every row is empty" in r.json()["detail"]["message"]
