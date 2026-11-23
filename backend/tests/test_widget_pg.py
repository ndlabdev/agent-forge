"""Agent widgets on real Postgres: what a website visitor's run may use, the
daily cap and the share of runs at once, who a widget still answers for, and
where its page may be framed. Skipped unless TEST_PG_URL is set."""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

PG_URL = os.environ.get("TEST_PG_URL")
pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]

EMBED = {"origin": "http://test"}  # what the embed page's own requests carry
VISITOR_A = "a" * 43  # a visitor's token: what their browser made and keeps
VISITOR_B = "b" * 43


def _app() -> str:
    from urllib.parse import urlparse
    from app.config import get_settings
    url = urlparse(get_settings().FRONTEND_URL)
    return f"{url.scheme}://{url.netloc}"


APP = _app()
TOOLS = ["web_search", "calculator", "code_execute", "email_send", "http_request"]


@pytest.fixture(scope="module")
def migrated():
    backend = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=backend,
                   env={**os.environ, "DATABASE_URL": PG_URL}, check=True, capture_output=True)
    yield


class FakeRedis:
    """What the widget code asks of Redis: a key-value store (the cached look),
    a run's event log and a pub/sub channel."""

    def __init__(self) -> None:
        self.kv: dict[str, str] = {}
        self.gets = 0
        self.logs: dict[str, list[str]] = {}
        self.live: list[str] = []  # published after subscribing
        self.fail = False

    async def get(self, key: str) -> str | None:
        if self.fail:
            raise ConnectionError("redis down")
        self.gets += 1
        return self.kv.get(key)

    async def set(self, key: str, value: str, ex: int | None = None, nx: bool = False) -> bool:
        if self.fail:
            raise ConnectionError("redis down")
        if nx and key in self.kv:
            return False
        self.kv[key] = value
        return True

    async def delete(self, *keys: str) -> int:
        return sum(self.kv.pop(k, None) is not None for k in keys)

    async def lrange(self, key: str, _start: int, _end: int) -> list[str]:
        return list(self.logs.get(key, []))

    def pubsub(self) -> "FakePubSub":
        return FakePubSub(self)


class FakePubSub:
    def __init__(self, redis: FakeRedis) -> None:
        self.redis = redis

    async def __aenter__(self) -> "FakePubSub":
        return self

    async def __aexit__(self, *_a: Any) -> None:
        return None

    async def subscribe(self, _channel: str) -> None:
        return None

    async def listen(self):
        import asyncio
        for data in self.redis.live:
            yield {"type": "message", "data": data}
        await asyncio.sleep(3600)  # nothing more is published


class FakeSocket:
    """A WebSocket from a browser: its headers, what it was sent, how it closed."""

    def __init__(self, origin: str | None = "http://test", host: str = "test", visitor: str | None = VISITOR_A) -> None:
        self.headers = {"host": host, **({"origin": origin} if origin else {}),
                        **({"sec-websocket-protocol": f"visitor.{visitor}"} if visitor else {})}
        self.subprotocol: str | None = None
        self.client = type("C", (), {"host": "203.0.113.9"})()
        self.sent: list[dict] = []
        self.accepted = False
        self.closed: int | None = None

    async def accept(self, subprotocol: str | None = None) -> None:
        self.accepted, self.subprotocol = True, subprotocol

    async def send_text(self, text: str) -> None:
        import json
        self.sent.append(json.loads(text))

    async def close(self, code: int = 1000) -> None:
        if self.closed is None:
            self.closed = code


def _event(seq: int, event: str, data: dict) -> str:
    import json
    return json.dumps({"seq": seq, "event": event, "data": data})


async def _maker_manages(db: Any, agent: Any) -> None:
    """As POST /agents does: a member who makes an organization's agent is
    given manage on it (core/agent_access)."""
    if not agent.org_id:
        return
    from sqlalchemy import select as _select
    from app.models.agent_assignment import AgentAssignment
    from app.models.org_member import OrgMember
    role = (await db.execute(_select(OrgMember.role).where(
        OrgMember.org_id == agent.org_id, OrgMember.user_id == agent.user_id))).scalar_one_or_none()
    if role == "member":
        db.add(AgentAssignment(org_id=agent.org_id, agent_id=agent.id, user_id=agent.user_id, level="manage"))


class World:
    def __init__(self, factory: async_sessionmaker, users: list[Any], client: AsyncClient, current: dict) -> None:
        self.factory, self.users, self.client, self.current = factory, users, client, current
        self.enqueued: list[str] = []
        self.tools_seen: list[list[str]] = []  # the tools each LLM call was given
        self.prompts: list[list[str]] = []  # the messages each LLM call was given

    def as_user(self, i: int) -> None:
        self.current["user"] = self.users[i]

    async def agent(self, owner: int = 0, org_id: str | None = None, **fields: Any) -> str:
        from app.models.agent import Agent
        async with self.factory() as db:
            agent = Agent(user_id=self.users[owner].id, org_id=org_id, name=f"a{uuid.uuid4().hex[:4]}",
                          system_prompt="s", **{"model_preference": "gemini-3.5-flash-lite", **fields})
            db.add(agent)
            await db.flush()
            await _maker_manages(db, agent)
            await db.commit()
        return agent.id

    async def org(self, owner: int, members: list[int], tier: str = "pro", credits: int = 500) -> str:
        from app.models.org_member import OrgMember
        from app.models.organization import Organization
        from app.models.user import User
        async with self.factory() as db:
            org = Organization(name="o", slug=f"o-{uuid.uuid4().hex[:8]}", owner_id=self.users[owner].id,
                               tier=tier, credits=credits)
            db.add(org)
            await db.flush()
            db.add(OrgMember(org_id=org.id, user_id=self.users[owner].id, role="owner"))
            for m in members:
                db.add(OrgMember(org_id=org.id, user_id=self.users[m].id, role="member"))
            for i in [owner, *members]:
                await db.execute(update(User).where(User.id == self.users[i].id).values(active_org_id=org.id))
                self.users[i].active_org_id = org.id
            await db.commit()
        return org.id

    async def widget(self, agent_id: str, **body: Any) -> dict:
        r = await self.client.post(f"/api/v1/agents/{agent_id}/widget", json={"allowed_domains": [], **body})
        assert r.status_code == 201, r.text
        return r.json()["data"]

    async def chat(self, key: str, message: str = "hi", headers: dict | None = EMBED,
                   visitor: str | None = VISITOR_A) -> Any:
        h = {**(headers or {}), **({"X-Widget-Visitor": visitor} if visitor else {})}
        return await self.client.post(f"/api/v1/widget/{key}/chat", json={"message": message}, headers=h)

    async def conversation(self, key: str, visitor: str | None = VISITOR_A) -> Any:
        return await self.client.get(f"/api/v1/widget/{key}/conversation",
                                     headers={"X-Widget-Visitor": visitor} if visitor else {})

    async def visitor_run(self, agent_id: str, widget_id: str, visitor: str = VISITOR_A, **run: Any) -> str:
        """A run in the conversation of the visitor holding *visitor* (made as a chat would)."""
        from app.core.widgets import token_hash
        from app.models.agent_widget import WidgetVisitor
        from app.models.chat import ChatMessage, ChatSession
        from app.models.run import Run
        hashed = token_hash(visitor)
        async with self.factory() as db:
            v = (await db.execute(select(WidgetVisitor).where(
                WidgetVisitor.widget_id == widget_id, WidgetVisitor.token_hash == hashed))).scalar_one_or_none()
            if v is None:
                session = ChatSession(agent_id=agent_id, user_id=self.users[0].id, origin="widget", title="Visitor")
                db.add(session)
                await db.flush()
                v = WidgetVisitor(widget_id=widget_id, token_hash=hashed, chat_session_id=session.id)
                db.add(v)
            seq = (await db.execute(select(func.coalesce(func.max(ChatMessage.sequence), 0)).where(
                ChatMessage.session_id == v.chat_session_id))).scalar()
            r = Run(agent_id=agent_id, user_id=self.users[0].id, task="hello", origin="widget", **run)
            db.add(r)
            await db.flush()
            db.add_all([ChatMessage(session_id=v.chat_session_id, sequence=seq + 1, role="user", content="hello"),
                        ChatMessage(session_id=v.chat_session_id, sequence=seq + 2, role="assistant",
                                    content=run.get("result") or "", run_id=r.id)])
            await db.commit()
            return r.id

    async def session_of(self, widget_id: str, visitor: str = VISITOR_A) -> Any:
        from app.core.widgets import token_hash
        from app.models.agent_widget import WidgetVisitor
        from app.models.chat import ChatSession
        async with self.factory() as db:
            return (await db.execute(select(ChatSession).join(
                WidgetVisitor, WidgetVisitor.chat_session_id == ChatSession.id).where(
                WidgetVisitor.widget_id == widget_id, WidgetVisitor.token_hash == token_hash(visitor)))).scalar_one_or_none()

    async def finish_all(self) -> None:
        """Every run ends (so none holds a place among the runs at once)."""
        from app.models.run import Run
        async with self.factory() as db:
            await db.execute(update(Run).where(Run.user_id.in_([u.id for u in self.users]))
                             .values(status="success", completed_at=datetime.now(timezone.utc)))
            await db.commit()

    async def usage(self, widget_id: str) -> tuple[int, int] | None:
        from app.models.agent_widget import WidgetUsage
        async with self.factory() as db:
            row = (await db.execute(select(WidgetUsage.messages, WidgetUsage.notified).where(
                WidgetUsage.widget_id == widget_id))).one_or_none()
        return tuple(row) if row else None

    async def notices(self, user: int) -> list[Any]:
        from app.models.notification import Notification
        async with self.factory() as db:
            return list((await db.execute(select(Notification).where(
                Notification.user_id == self.users[user].id, Notification.event == "widget_limit")
                .order_by(Notification.created_at))).scalars())

    async def runs(self, agent_id: str) -> list[Any]:
        from app.models.run import Run
        async with self.factory() as db:
            return list((await db.execute(select(Run).where(Run.agent_id == agent_id))).scalars())

    async def new_run(self, agent_id: str, user: int = 0, **fields: Any) -> str:
        from app.models.run import Run
        async with self.factory() as db:
            run = Run(agent_id=agent_id, user_id=self.users[user].id, task="hello", **fields)
            db.add(run)
            await db.commit()
            return run.id


@pytest_asyncio.fixture()
async def w(migrated, monkeypatch):
    from app import create_app
    from app.api import deps
    from app.api.v1 import widgets as widgets_api
    from app.config import get_settings
    from app.core.database import get_db, get_read_db
    from app.core.rate_limit import run_rate_limit, run_rating_rate_limit
    from app.core.providers.fake_adapter import FakeAdapter
    from app.models.user import User
    from app.workers import tasks

    engine = create_async_engine(PG_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as db:
        users = [User(email=f"{uuid.uuid4().hex[:10]}@widget.test", name=f"u{i}", tier="pro", credits=500,
                      is_active=True, is_verified=True) for i in range(3)]
        db.add_all(users)
        await db.commit()
    current = {"user": users[0]}

    async def _get_db():
        async with factory() as db:
            yield db

    async def no_limit(*_a: Any, **_kw: Any) -> None:  # the limiter needs Redis
        return None
    monkeypatch.setattr(widgets_api, "check_rate_limit", no_limit)
    from app.api.v1 import runs as runs_api
    from app.core import redis_client
    fake_redis = FakeRedis()

    async def get_fake_redis() -> FakeRedis:
        return fake_redis
    monkeypatch.setattr(redis_client, "get_redis", get_fake_redis)
    monkeypatch.setattr(runs_api, "get_pubsub_redis", get_fake_redis)
    monkeypatch.setattr(widgets_api, "AsyncSessionFactory", factory)

    # The engine, for real, with the load-test model; what each call is offered is recorded.
    settings = get_settings()
    monkeypatch.setattr(settings, "FAKE_LLM_ENABLED", True)
    monkeypatch.setattr(settings, "FAKE_LLM_LATENCY_MS", 0)
    monkeypatch.setattr(settings, "OTEL_EXPORTER_OTLP_ENDPOINT", "")
    monkeypatch.setattr(tasks.infra, "_get_session_factory", lambda: factory)

    async def publish(*_a: Any) -> None:
        return None
    monkeypatch.setattr(tasks.infra, "_publish", publish)
    monkeypatch.setattr(tasks.store_run_memory_task, "delay", lambda *_a: None)
    monkeypatch.setattr(tasks.export_run_trace_task, "delay", lambda *_a: None)
    original_call = FakeAdapter.call

    app = create_app()
    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[get_read_db] = _get_db
    app.dependency_overrides[deps.get_current_user] = lambda: current["user"]
    app.dependency_overrides[deps.get_current_user_or_api_key] = lambda: current["user"]
    app.dependency_overrides[run_rate_limit] = lambda: None
    app.dependency_overrides[run_rating_rate_limit] = lambda: None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            world = World(factory, users, client, current)
            world.redis = fake_redis

            async def call(self: Any, model: str, system_prompt: str, messages: list, tools: Any = None, **kw: Any):
                world.tools_seen.append(sorted(t.name for t in tools or []))
                world.prompts.append([str(m.get("content")) for m in messages])
                return await original_call(self, model, system_prompt, messages, tools, **kw)
            monkeypatch.setattr(FakeAdapter, "call", call)
            monkeypatch.setattr(tasks.run_agent_task, "delay", world.enqueued.append)
            monkeypatch.setattr(tasks.run_chat_message_task, "delay", world.enqueued.append)
            yield world
    finally:
        async with factory() as db:
            await db.execute(delete(User).where(User.id.in_([u.id for u in users])))
            await db.commit()
        await engine.dispose()


async def _execute(w: World, run_id: str) -> Any:
    from app.models.run import Run
    from app.workers import tasks
    await tasks.agent_run._execute_inner(run_id, object())
    async with w.factory() as db:
        return await db.get(Run, run_id)


# ── Tools: what a visitor's run is offered ───────────────────


async def test_a_visitors_run_gets_the_read_only_tools_only(w):
    agent = await w.agent(tools=TOOLS, model_preference="loadtest-fake")
    await w.widget(agent)
    run = await _execute(w, await w.new_run(agent, origin="widget"))
    assert run.status == "success", run.error_message
    # Not email_send / http_request (actions), not code_execute (unless the owner allows it).
    assert w.tools_seen == [["calculator", "web_search"]]

    # The same agent, run by its owner: every tool.
    w.tools_seen.clear()
    await _execute(w, await w.new_run(agent))
    assert w.tools_seen == [sorted(TOOLS)]


async def test_the_owner_can_allow_action_tools_but_never_one_that_waits_for_approval(w):
    agent = await w.agent(tools=TOOLS, model_preference="loadtest-fake",
                          approval_config={"enabled": True, "tools": ["http_request"]})
    await w.widget(agent, visitor_tools=["email_send", "code_execute", "http_request"])
    await _execute(w, await w.new_run(agent, origin="widget"))
    # http_request waits for a person to approve: no one is there for a visitor.
    assert w.tools_seen == [["calculator", "code_execute", "email_send", "web_search"]]


async def test_a_run_started_from_a_visitors_run_gets_no_action_tool(w):
    from app.workers import tasks
    agent = await w.agent(tools=TOOLS, model_preference="loadtest-fake")
    await w.widget(agent, visitor_tools=["email_send"])
    parent = await w.new_run(agent, origin="widget")
    child = await w.new_run(agent, origin=tasks.inherit_origin("widget"), parent_run_id=parent)
    await _execute(w, child)
    assert w.tools_seen == [["calculator", "web_search"]]
    assert tasks.inherit_origin("widget") == "widget" and tasks.inherit_origin("webhook") is None


async def test_a_visitors_run_cannot_delegate_to_the_owners_other_agents(w):
    helper = await w.agent(model_preference="loadtest-fake")
    agent = await w.agent(tools=["calculator"], model_preference="loadtest-fake",
                          collaboration_config={"enabled": True, "allowed_agent_ids": [helper]})
    await w.widget(agent)
    await _execute(w, await w.new_run(agent))
    # The owner's run can (with the notes its sub-agents share).
    assert w.tools_seen == [["calculator", "delegate_to_agent", "read_shared_state", "write_shared_state"]]
    w.tools_seen.clear()
    await _execute(w, await w.new_run(agent, origin="widget"))
    assert w.tools_seen == [["calculator"]]


async def test_only_the_agents_own_action_tools_can_be_opened_to_visitors(w):
    agent = await w.agent(tools=TOOLS)
    r = await w.client.post(f"/api/v1/agents/{agent}/widget", json={"visitor_tools": ["slack_notify"]})
    assert (r.status_code, r.json()["detail"]["code"]) == (422, "UNKNOWN_TOOLS")
    r = await w.client.post(f"/api/v1/agents/{agent}/widget", json={"visitor_tools": ["calculator"]})
    assert r.status_code == 422  # already allowed: not an action tool
    made = await w.widget(agent, visitor_tools=["email_send", "email_send"])
    assert made["visitor_tools"] == ["email_send"]
    assert made["action_tools"] == ["code_execute", "email_send", "http_request"]
    assert (made["daily_limit"], made["messages_today"]) == (500, 0)


# ── A message ────────────────────────────────────────────────


async def test_a_message_from_the_embed_page_makes_a_run_of_the_owners(w):
    agent = await w.agent()
    made = await w.widget(agent)
    r = await w.chat(made["widget_key"])
    assert r.status_code == 201, r.text
    [run] = await w.runs(agent)
    assert (run.origin, run.user_id, r.json()["data"]["run_id"]) == ("widget", w.users[0].id, run.id)
    assert run.memory_subject is None  # a visitor is no one the owner's memory knows
    session = await w.session_of(made["id"])
    assert (session.origin, session.user_id, session.message_count) == ("widget", w.users[0].id, 1)
    assert len(w.enqueued) == 1  # the chat worker, with the conversation's history
    assert await w.usage(made["id"]) == (1, 0)


@pytest.mark.parametrize("headers", [None, {"origin": "https://evil.example"}, {"origin": "null"}])
async def test_a_message_from_anywhere_but_the_embed_page_is_refused(w, headers):
    agent = await w.agent()
    made = await w.widget(agent)
    r = await w.chat(made["widget_key"], headers=headers)
    assert (r.status_code, r.json()["detail"]["code"]) == (403, "NOT_FROM_WIDGET")
    assert await w.runs(agent) == [] and await w.usage(made["id"]) is None


async def test_the_daily_cap_counts_in_the_database_and_tells_the_owner_once_at_80_and_100(w):
    agent = await w.agent()
    made = await w.widget(agent, daily_limit=10)

    async def send(n: int) -> None:
        for _ in range(n):
            assert (await w.chat(made["widget_key"])).status_code == 201
            await w.finish_all()  # so the share of runs at once isn't what stops them
    await send(7)
    assert await w.notices(0) == []
    await send(2)  # 8 and 9 of 10: one notice for 80%
    [n80] = await w.notices(0)
    assert "80%" in n80.title and "8 of 10" in n80.body
    await send(1)  # 10 of 10
    r = await w.chat(made["widget_key"])
    assert (r.status_code, r.json()["detail"]["code"]) == (429, "WIDGET_DAILY_LIMIT")
    assert await w.usage(made["id"]) == (10, 100)
    assert len(await w.runs(agent)) == 10
    n80, n100 = await w.notices(0)
    assert "reached today's limit" in n100.title
    # The Widget tab shows today's count.
    r = await w.client.get(f"/api/v1/agents/{agent}/widget")
    assert r.json()["data"]["messages_today"] == 10


async def test_a_message_that_makes_no_run_is_not_counted(w):
    from app.models.user import User
    agent = await w.agent()
    made = await w.widget(agent)
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[0].id).values(credits=0))
        await db.commit()
    r = await w.chat(made["widget_key"])
    # The visitor isn't told about the owner's credits.
    assert (r.status_code, r.json()["detail"]["code"]) == (503, "WIDGET_UNAVAILABLE")
    assert "credit" not in r.text.lower()
    assert await w.usage(made["id"]) is None  # rolled back with the run that wasn't made


async def test_widget_runs_hold_at_most_half_of_the_owners_runs_at_once(w):
    agent = await w.agent()
    made = await w.widget(agent)
    for _ in range(5):  # Pro: 10 at once, so 5 for the widget
        await w.new_run(agent, origin="widget", status="running")
    r = await w.chat(made["widget_key"])
    assert (r.status_code, r.json()["detail"]["code"]) == (429, "WIDGET_BUSY")
    assert await w.usage(made["id"]) is None
    # The owner's own runs still have room.
    r = await w.client.post(f"/api/v1/agents/{agent}/run", json={"task": "mine"})
    assert r.status_code == 201, r.text


async def test_messages_at_once_cannot_overshoot_the_share(w):
    import asyncio
    agent = await w.agent()
    made = await w.widget(agent)
    got = await asyncio.gather(*(w.chat(made["widget_key"]) for _ in range(12)))
    codes = sorted(r.status_code for r in got)
    assert codes == [201] * 5 + [429] * 7, codes  # Pro: 10 at once, 5 for the widget
    assert len(await w.runs(agent)) == 5 and await w.usage(made["id"]) == (5, 0)


async def test_an_agent_that_waits_for_approvals_does_not_answer_visitors(w):
    agent = await w.agent()
    made = await w.widget(agent)
    from app.models.agent import Agent
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == agent).values(pipeline=[
            {"id": "s1", "step_type": "approval", "name": "ok?"}]))
        await db.commit()
    r = await w.chat(made["widget_key"])
    assert (r.status_code, r.json()["detail"]["code"]) == (400, "NOT_FOR_VISITORS")


# ── Plans and organizations ──────────────────────────────────


async def test_a_free_plan_cannot_make_a_widget_and_one_made_before_answers_no_one(w):
    from app.models.user import User
    agent = await w.agent()
    made = await w.widget(agent)
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[0].id).values(tier="free"))
        await db.commit()
    w.users[0].tier = "free"
    r = await w.chat(made["widget_key"])
    assert (r.status_code, r.json()["detail"]["code"]) == (403, "PLAN_REQUIRED")
    r = await w.client.post(f"/api/v1/agents/{await w.agent()}/widget", json={})
    assert (r.status_code, r.json()["detail"]["code"]) == (403, "UPGRADE_REQUIRED")
    r = await w.client.patch(f"/api/v1/agents/{agent}/widget", json={"is_active": True})
    assert r.status_code == 403
    r = await w.client.patch(f"/api/v1/agents/{agent}/widget", json={"is_active": False})
    assert r.status_code == 200  # turning it off is always allowed


async def test_an_organizations_agent_goes_by_its_plan_and_pays_from_its_pool(w):
    from app.models.organization import Organization
    org = await w.org(0, [1], tier="pro", credits=500)
    agent = await w.agent(owner=1, org_id=org)
    w.as_user(1)
    made = await w.widget(agent)
    r = await w.chat(made["widget_key"])
    assert r.status_code == 201, r.text
    async with w.factory() as db:
        await db.execute(update(Organization).where(Organization.id == org).values(credits=0))
        await db.commit()
    r = await w.chat(made["widget_key"])
    assert (r.status_code, r.json()["detail"]["code"]) == (503, "WIDGET_UNAVAILABLE")


async def test_leaving_the_organization_turns_the_members_widget_off(w):
    from app.core.agent_access import stop_for_org_exit
    from app.models.agent_widget import AgentWidget
    from app.models.org_member import OrgMember
    org = await w.org(0, [1])
    agent = await w.agent(owner=1, org_id=org)
    w.as_user(1)
    made = await w.widget(agent)
    async with w.factory() as db:
        await db.execute(delete(OrgMember).where(OrgMember.org_id == org, OrgMember.user_id == w.users[1].id))
        await db.commit()
    # Not a member any more: the widget answers no one, even before it is turned off.
    r = await w.chat(made["widget_key"])
    assert (r.status_code, r.json()["detail"]["code"]) == (404, "WIDGET_NOT_FOUND")
    async with w.factory() as db:
        await stop_for_org_exit(db, org, w.users[1].id)
        await db.commit()
        assert (await db.get(AgentWidget, made["id"])).is_active is False


# ── Where: the stream and the embed page ─────────────────────


async def test_the_stream_shows_only_a_run_of_the_visitors_own_conversation(w):
    from app.core import widgets
    agent, other = await w.agent(), await w.agent()
    made = await w.widget(agent)
    other_made = await w.widget(other)
    mine = await w.visitor_run(agent, made["id"], VISITOR_A)
    theirs = await w.visitor_run(agent, made["id"], VISITOR_B)
    owners = await w.new_run(agent)
    elsewhere = await w.visitor_run(other, other_made["id"], VISITOR_A)
    child = await w.new_run(agent, origin="widget", parent_run_id=mine)
    a = widgets.token_hash(VISITOR_A)
    async with w.factory() as db:
        found = {r: await widgets.run_for_stream(db, made["widget_key"], r, a)
                 for r in (mine, theirs, owners, elsewhere, child)}
    assert {r: bool(v) for r, v in found.items()} == {
        mine: True, theirs: False, owners: False, elsewhere: False, child: False}
    await w.client.patch(f"/api/v1/agents/{agent}/widget", json={"is_active": False})
    async with w.factory() as db:
        assert await widgets.run_for_stream(db, made["widget_key"], mine, a) is None


async def test_who_counts_as_the_embed_page():
    from app.core.widgets import from_embed_page
    assert from_embed_page("https://api.agentforge.dev", "api.agentforge.dev")
    assert from_embed_page("http://localhost:8000", "LOCALHOST:8000")
    assert not from_embed_page("https://evil.example", "api.agentforge.dev")
    assert not from_embed_page("https://api.agentforge.dev.evil.example", "api.agentforge.dev")
    assert not from_embed_page(None, "api.agentforge.dev")
    assert not from_embed_page("null", "api.agentforge.dev")


async def test_the_embed_page_may_be_framed_only_by_the_widgets_domains(w):
    agent = await w.agent()
    made = await w.widget(agent, allowed_domains=["shop.example"])
    r = await w.client.get(f"/api/v1/widget/embed/{made['widget_key']}")
    assert r.status_code == 200
    # …and this app, for the Widget tab's preview.
    assert r.headers["content-security-policy"] == f"frame-ancestors https://shop.example https://*.shop.example {APP}"
    assert "x-frame-options" not in r.headers
    open_ = await w.widget(await w.agent())
    r = await w.client.get(f"/api/v1/widget/embed/{open_['widget_key']}")
    assert r.headers["content-security-policy"] == "frame-ancestors *"
    r = await w.client.get("/api/v1/widget/embed/no-such-key")
    assert r.headers["content-security-policy"] == "frame-ancestors 'none'"


# ── G0.1: what a visitor's stream carries, and that it ends ──


async def _stream(w: World, key: str, run_id: str, sock: FakeSocket | None = None) -> FakeSocket:
    import asyncio
    from app.api.v1 import widgets as widgets_api
    sock = sock or FakeSocket()
    await asyncio.wait_for(widgets_api.widget_run_ws(key, run_id, sock), 10)
    return sock


async def test_the_stream_carries_the_answers_text_only_never_tools_or_the_owners_errors(w):
    agent = await w.agent()
    made = await w.widget(agent)
    run = await w.visitor_run(agent, made["id"], status="running")
    w.redis.logs[f"run:{run}:log"] = [
        _event(1, "tool_call", {"tool": "search_knowledge", "input": {"query": "internal price list"}}),
        _event(2, "tool_result", {"tool": "search_knowledge", "result": "secret margin 40%"}),
        _event(3, "text_delta", {"chunk": "Hel"}),
        _event(4, "done", {"status": "error", "result": "INSUFFICIENT_CREDITS"}),
    ]
    sock = await _stream(w, made["widget_key"], run)
    assert [e["event"] for e in sock.sent] == ["text_delta", "done"]
    assert sock.sent[0]["data"] == {"chunk": "Hel"}
    assert sock.sent[1]["data"]["status"] == "error"
    text = str(sock.sent)
    assert "INSUFFICIENT" not in text and "secret" not in text and "search_knowledge" not in text


async def test_an_answer_sent_live_reaches_the_visitor_once(w):
    agent = await w.agent()
    made = await w.widget(agent)
    run = await w.visitor_run(agent, made["id"], status="running")
    w.redis.logs[f"run:{run}:log"] = [_event(1, "text_delta", {"chunk": "Hi "})]
    w.redis.live = [_event(1, "text_delta", {"chunk": "Hi "}),  # already replayed from the log
                    _event(2, "text_delta", {"chunk": "there"}),
                    _event(3, "done", {"status": "success", "result": "Hi there"})]
    sock = await _stream(w, made["widget_key"], run)
    assert [(e["event"], e["data"].get("chunk") or e["data"].get("result")) for e in sock.sent] == [
        ("text_delta", "Hi "), ("text_delta", "there"), ("done", "Hi there")]


async def test_a_run_that_already_ended_is_told_at_once_the_owners_error_not_included(w):
    agent = await w.agent()
    made = await w.widget(agent)
    ok = await w.visitor_run(agent, made["id"], status="success", result="All good")
    failed = await w.visitor_run(agent, made["id"], status="error",
                             error_message="INSUFFICIENT_CREDITS: Need 3 credits for gemini-3.5-flash-lite")
    assert (await _stream(w, made["widget_key"], ok)).sent[0]["data"] == {"status": "success", "result": "All good"}
    sent = (await _stream(w, made["widget_key"], failed)).sent
    assert sent[0]["data"]["status"] == "error" and "credit" not in str(sent).lower()


async def test_a_stream_with_nothing_more_coming_ends_at_its_limit(w, monkeypatch):
    from app.api.v1 import widgets as widgets_api
    agent = await w.agent()
    made = await w.widget(agent)
    run = await w.visitor_run(agent, made["id"], status="running")
    monkeypatch.setattr(widgets_api, "MAX_EXTRA_TIMEOUT_SECONDS", 0)
    monkeypatch.setattr(widgets_api, "TIMEOUT_SECONDS", -29)  # a 1-second limit
    sock = await _stream(w, made["widget_key"], run)
    assert sock.sent == [] and sock.closed == 1001


async def test_the_stream_refuses_other_sites_and_other_runs(w):
    agent = await w.agent()
    made = await w.widget(agent)
    owners = await w.new_run(agent, status="running")
    sock = await _stream(w, made["widget_key"], owners)
    assert (sock.accepted, sock.closed) == (False, 4404)
    visitor = await w.visitor_run(agent, made["id"], status="running")
    sock = await _stream(w, made["widget_key"], visitor, FakeSocket(origin="https://evil.example"))
    assert (sock.accepted, sock.closed) == (False, 4403)
    # Another visitor's token, or none: not theirs to see.
    for token in (VISITOR_B, None, "short"):
        sock = await _stream(w, made["widget_key"], visitor, FakeSocket(visitor=token))
        assert (sock.accepted, sock.closed) == (False, 4404), token
    w.redis.logs[f"run:{visitor}:log"] = [_event(1, "done", {"status": "success", "result": "ok"})]
    sock = await _stream(w, made["widget_key"], visitor, FakeSocket(visitor=VISITOR_A))
    assert sock.accepted and sock.subprotocol == f"visitor.{VISITOR_A}"  # the browser expects it echoed


async def test_what_a_visitor_sees_of_each_event():
    import json
    from app.core.widgets import SORRY, visitor_event
    assert visitor_event({"event": "tool_call", "data": {"tool": "x"}}) is None
    assert visitor_event({"event": "step_done", "data": {}}) is None
    assert visitor_event({"event": "approval_needed", "data": {"tool_input": {}}}) is None
    assert json.loads(visitor_event({"event": "error", "data": {"message": "boom at db"}}))["data"]["result"] == SORRY
    done = json.loads(visitor_event({"event": "done", "data": {"status": "timeout", "result": "Task exceeded time limit"}}))
    assert done["data"] == {"status": "error", "result": SORRY}


# ── G0.1: the public look, from Redis ──


async def test_the_public_look_is_cached_and_dropped_when_the_widget_changes(w):
    from app.core import widgets
    agent = await w.agent()
    made = await w.widget(agent, allowed_domains=["shop.example"])
    key = made["widget_key"]
    r = await w.client.get(f"/api/v1/widget/{key}/config")
    assert r.status_code == 200 and r.headers["cache-control"] == "public, max-age=60"
    assert "domains" not in r.json()["data"]  # the page that embeds it needn't know
    assert widgets._config_key(key) in w.redis.kv
    # Served from the cache: the database isn't asked (a stale row stays unseen)…
    from app.models.agent_widget import AgentWidget
    async with w.factory() as db:
        await db.execute(update(AgentWidget).where(AgentWidget.id == made["id"]).values(config={"title": "stale"}))
        await db.commit()
    assert (await w.client.get(f"/api/v1/widget/{key}/config")).json()["data"]["config"]["title"] != "stale"
    # …until the widget is saved: the framing follows at once.
    await w.client.patch(f"/api/v1/agents/{agent}/widget", json={"allowed_domains": ["other.example"]})
    r = await w.client.get(f"/api/v1/widget/embed/{key}")
    assert r.headers["content-security-policy"] == f"frame-ancestors https://other.example https://*.other.example {APP}"
    # Turned off: gone at once.
    await w.client.patch(f"/api/v1/agents/{agent}/widget", json={"is_active": False})
    assert (await w.client.get(f"/api/v1/widget/{key}/config")).status_code == 404
    assert (await w.client.get(f"/api/v1/widget/embed/{key}")).headers["content-security-policy"] == "frame-ancestors 'none'"


async def test_a_new_key_or_a_deleted_widget_or_agent_leaves_nothing_cached(w):
    agent = await w.agent()
    made = await w.widget(agent)
    old = made["widget_key"]
    await w.client.get(f"/api/v1/widget/{old}/config")
    new = (await w.client.post(f"/api/v1/agents/{agent}/widget/regenerate-key")).json()["data"]["widget_key"]
    assert (await w.client.get(f"/api/v1/widget/{old}/config")).status_code == 404
    assert (await w.client.get(f"/api/v1/widget/{new}/config")).status_code == 200
    r = await w.client.put(f"/api/v1/agents/{agent}", json={"name": "Renamed"})
    assert r.status_code == 200, r.text
    assert (await w.client.get(f"/api/v1/widget/{new}/config")).json()["data"]["agent_name"] == "Renamed"
    assert (await w.client.delete(f"/api/v1/agents/{agent}")).status_code == 204
    assert (await w.client.get(f"/api/v1/widget/{new}/config")).status_code == 404


async def test_a_made_up_key_is_remembered_briefly_and_redis_down_falls_back_to_the_database(w):
    from app.core import widgets
    assert (await w.client.get("/api/v1/widget/no-such-key/config")).status_code == 404
    asked = w.redis.gets
    assert (await w.client.get("/api/v1/widget/no-such-key/config")).status_code == 404
    assert w.redis.gets == asked + 1 and widgets._config_key("no-such-key") in w.redis.kv
    made = await w.widget(await w.agent())
    w.redis.fail = True
    assert (await w.client.get(f"/api/v1/widget/{made['widget_key']}/config")).status_code == 200


async def test_leaving_the_organization_drops_the_cached_look(w):
    from app.core import widgets
    from app.core.agent_access import stop_for_org_exit
    org = await w.org(0, [1])
    agent = await w.agent(owner=1, org_id=org)
    w.as_user(1)
    made = await w.widget(agent)
    await w.client.get(f"/api/v1/widget/{made['widget_key']}/config")
    assert widgets._config_key(made["widget_key"]) in w.redis.kv
    async with w.factory() as db:
        await stop_for_org_exit(db, org, w.users[1].id)
        await db.commit()
    assert (await w.client.get(f"/api/v1/widget/{made['widget_key']}/config")).status_code == 404


# ── The reaper tells whoever still watches ──


async def test_a_reaped_run_sends_done(w, monkeypatch):
    from datetime import timedelta
    from app.workers import tasks
    agent = await w.agent()
    run = await w.new_run(agent, origin="widget", status="running")
    from app.models.run import Run
    async with w.factory() as db:
        await db.execute(update(Run).where(Run.id == run).values(
            created_at=datetime.now(timezone.utc) - timedelta(hours=2)))
        await db.commit()
    sent: list[tuple[str, str, dict]] = []

    async def publish(_c: Any, channel: str, event: str, data: dict) -> None:
        sent.append((channel, event, data))
    monkeypatch.setattr(tasks.infra, "_publish", publish)

    async def redis() -> FakeRedis:
        return w.redis
    monkeypatch.setattr(tasks.infra, "_get_redis", redis)
    await tasks.recovery._reap_stuck_runs()
    assert (f"run:{run}", "done") in [(c, e) for c, e, _ in sent]
    async with w.factory() as db:
        assert (await db.get(Run, run)).status == "timeout"


# ── G1: a visitor's conversation ─────────────────────────────


async def _answer(w: World, assistant_message_id: str) -> None:
    """What the chat worker does with the message it was handed: the history
    of the conversation, then the run (the load-test model answers)."""
    from app.core.engine import truncate_chat_history
    from app.models.chat import ChatMessage
    from app.workers import tasks
    async with w.factory() as db:
        msg = await db.get(ChatMessage, assistant_message_id)
        history = await tasks.chat_history._build_chat_history(db, msg.session_id, msg.sequence - 1)
    await tasks.agent_run._execute_inner(msg.run_id, object(), history=truncate_chat_history(history), chat_message_id=msg.id)


async def test_the_second_message_is_answered_knowing_the_first(w):
    agent = await w.agent(model_preference="loadtest-fake")
    made = await w.widget(agent)
    assert (await w.chat(made["widget_key"], "My name is Lan.")).status_code == 201
    await _answer(w, w.enqueued[-1])
    assert (await w.chat(made["widget_key"], "What is my name?")).status_code == 201
    await _answer(w, w.enqueued[-1])
    first, second = w.prompts
    assert not any("Lan" in m for m in first[:-1])
    assert any("My name is Lan." in m for m in second[:-1])  # the history came with it
    session = await w.session_of(made["id"])
    assert session.message_count == 4  # two turns: each a message and its answer


async def test_another_visitor_has_their_own_conversation_and_cannot_read_this_one(w):
    agent = await w.agent()
    made = await w.widget(agent)
    await w.chat(made["widget_key"], "secret of A", visitor=VISITOR_A)
    await w.finish_all()
    await w.chat(made["widget_key"], "more from A", visitor=VISITOR_A)  # the same conversation
    await w.chat(made["widget_key"], "hello from B", visitor=VISITOR_B)
    a, b = await w.session_of(made["id"], VISITOR_A), await w.session_of(made["id"], VISITOR_B)
    assert a.id != b.id
    seen_by_b = (await w.conversation(made["widget_key"], VISITOR_B)).json()["data"]["messages"]
    assert [m["content"] for m in seen_by_b if m["role"] == "user"] == ["hello from B"]
    # The widget's own stats: two conversations.
    r = await w.client.get(f"/api/v1/agents/{agent}/widget")
    assert r.json()["data"]["total_conversations"] == 2


async def test_a_reload_shows_the_conversation_again(w):
    from app.core.widgets import SORRY
    agent = await w.agent()
    made = await w.widget(agent)
    done = await w.visitor_run(agent, made["id"], status="success", result="Answer one")
    failed = await w.visitor_run(agent, made["id"], status="error", error_message="INSUFFICIENT_CREDITS: Need 3")
    pending = await w.visitor_run(agent, made["id"], status="running")
    r = await w.conversation(made["widget_key"])
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    msgs = r.json()["data"]["messages"]
    assert [(m["role"], m["content"]) for m in msgs[:4]] == [
        ("user", "hello"), ("assistant", "Answer one"), ("user", "hello"), ("assistant", SORRY)]
    assert msgs[5] == {"role": "assistant", "content": "", "pending": True, "run_id": pending}
    # A finished answer carries its run (to rate it); a failed one carries nothing of it.
    assert msgs[1]["run_id"] == done and "INSUFFICIENT" not in r.text and failed not in r.text
    # No token, or someone else's, or the wrong widget: nothing of it.
    assert (await w.conversation(made["widget_key"], None)).status_code == 400
    assert (await w.conversation(made["widget_key"], VISITOR_B)).json()["data"]["messages"] == []
    other = await w.widget(await w.agent())
    assert (await w.conversation(other["widget_key"])).json()["data"]["messages"] == []


async def test_a_message_without_a_visitor_token_is_refused(w):
    made = await w.widget(await w.agent())
    for token in (None, "short", "a" * 42, "a" * 43 + "!"):
        r = await w.chat(made["widget_key"], visitor=token)
        assert (r.status_code, r.json()["detail"]["code"]) == (400, "VISITOR_REQUIRED"), token


async def test_each_visitor_has_a_daily_limit_of_their_own(w, monkeypatch):
    from app.core import widgets
    from app.models.agent_widget import WidgetVisitor
    monkeypatch.setattr(widgets, "VISITOR_DAILY_LIMIT", 2)
    agent = await w.agent()
    made = await w.widget(agent)
    for _ in range(2):
        assert (await w.chat(made["widget_key"])).status_code == 201
        await w.finish_all()
    r = await w.chat(made["widget_key"])
    assert (r.status_code, r.json()["detail"]["code"]) == (429, "VISITOR_DAILY_LIMIT")
    assert await w.usage(made["id"]) == (2, 0)  # the refused one isn't counted for the widget either
    assert (await w.chat(made["widget_key"], visitor=VISITOR_B)).status_code == 201  # others still can
    await w.finish_all()
    # A new day: again.
    from datetime import timedelta
    async with w.factory() as db:
        await db.execute(update(WidgetVisitor).values(day=datetime.now(timezone.utc).date() - timedelta(days=1)))
        await db.commit()
    assert (await w.chat(made["widget_key"])).status_code == 201
    async with w.factory() as db:
        from app.core.widgets import token_hash
        counted = (await db.execute(select(WidgetVisitor.messages_today).where(
            WidgetVisitor.token_hash == token_hash(VISITOR_A)))).scalar_one()
    assert counted == 1  # the new day starts again at 1


async def test_a_long_or_silent_conversation_starts_over_and_the_old_one_stays_for_the_owner(w, monkeypatch):
    from datetime import timedelta
    from app.core import widgets
    from app.models.chat import ChatSession
    monkeypatch.setattr(widgets, "CONVERSATION_MAX_TURNS", 2)
    agent = await w.agent()
    made = await w.widget(agent)
    for _ in range(2):
        await w.chat(made["widget_key"])
        await w.finish_all()
    first = await w.session_of(made["id"])
    await w.chat(made["widget_key"])  # turn 3: a new conversation
    await w.finish_all()
    second = await w.session_of(made["id"])
    assert second.id != first.id
    assert (await w.conversation(made["widget_key"])).json()["data"]["messages"][0]["role"] == "user"
    async with w.factory() as db:  # a day of silence
        await db.execute(update(ChatSession).where(ChatSession.id == second.id).values(
            last_message_at=datetime.now(timezone.utc) - timedelta(hours=25)))
        await db.commit()
    assert (await w.conversation(made["widget_key"])).json()["data"]["messages"] == []
    await w.chat(made["widget_key"])
    third = await w.session_of(made["id"])
    assert third.id not in (first.id, second.id)
    r = await w.client.get(f"/api/v1/agents/{agent}/widget/conversations")
    assert {c["id"] for c in r.json()["data"]} == {first.id, second.id, third.id}


async def test_the_owner_lists_reads_and_deletes_conversations(w):
    agent = await w.agent()
    made = await w.widget(agent)
    await w.chat(made["widget_key"], "Do you ship to Hanoi?", visitor=VISITOR_A)
    await w.chat(made["widget_key"], "hello", visitor=VISITOR_B)
    # The owner's own chat with the agent isn't a visitor's.
    own = (await w.client.post(f"/api/v1/agents/{agent}/chat/sessions", json={"title": "mine"})).json()["data"]["id"]
    from app.models.chat import ChatSession
    async with w.factory() as db:
        await db.execute(update(ChatSession).where(ChatSession.id == own).values(last_message_at=func.now()))
        await db.commit()
    r = await w.client.get(f"/api/v1/agents/{agent}/widget/conversations", params={"limit": 1})
    page1 = r.json()
    assert len(page1["data"]) == 1 and page1["next_before"]
    page2 = (await w.client.get(f"/api/v1/agents/{agent}/widget/conversations",
                                params={"limit": 1, "before": page1["next_before"]})).json()
    ids = [page1["data"][0]["id"], page2["data"][0]["id"]]
    assert own not in ids
    a = await w.session_of(made["id"], VISITOR_A)
    assert a.id in ids and page2["next_before"] is None
    # Read like any chat, and gone from the app's own chat list.
    msgs = (await w.client.get(f"/api/v1/chat/sessions/{a.id}")).json()["data"]["messages"]
    assert msgs[0]["content"] == "Do you ship to Hanoi?"
    listed = (await w.client.get(f"/api/v1/agents/{agent}/chat/sessions")).json()["data"]
    assert a.id not in [x["id"] for x in listed]
    # Deleted: the visitor's next message starts a new one.
    assert (await w.client.delete(f"/api/v1/chat/sessions/{a.id}")).status_code == 200
    assert (await w.conversation(made["widget_key"])).json()["data"]["messages"] == []
    await w.finish_all()
    assert (await w.chat(made["widget_key"], "again", visitor=VISITOR_A)).status_code == 201
    assert (await w.session_of(made["id"], VISITOR_A)).id != a.id
    # Someone else's agent: not theirs to list.
    w.as_user(1)
    assert (await w.client.get(f"/api/v1/agents/{agent}/widget/conversations")).status_code == 404


async def test_silent_visitors_are_pruned_and_their_conversations_stay(w):
    from datetime import timedelta
    from app.core import widgets
    from app.models.agent_widget import WidgetVisitor
    agent = await w.agent()
    made = await w.widget(agent)
    await w.chat(made["widget_key"])
    session = await w.session_of(made["id"])
    async with w.factory() as db:
        await db.execute(update(WidgetVisitor).values(last_seen_at=datetime.now(timezone.utc) - timedelta(days=91)))
        await db.commit()
        visitors, _ = await widgets.prune(db)
        await db.commit()
    assert visitors >= 1 and await w.session_of(made["id"]) is None
    from app.models.chat import ChatSession
    async with w.factory() as db:
        assert await db.get(ChatSession, session.id) is not None


# ── G2: what the widget shows ────────────────────────────────


async def test_the_look_validates_what_reaches_a_stranger_s_page(w):
    agent = await w.agent()
    for bad in ({"logo_url": "http://x.com/a.png"}, {"logo_url": "javascript:alert(1)"},
                {"logo_url": 'https://x.com/a"onerror=1'}, {"starters": ["a", "b", "c", "d", "e"]},
                {"starters": ["x" * 121]}, {"language": "fr"}):
        r = await w.client.post(f"/api/v1/agents/{agent}/widget", json={"config": bad})
        assert r.status_code == 422, bad
    made = await w.widget(agent, config={"logo_url": "https://cdn.example/logo.png", "starters": ["Hours?", "Prices?"],
                                         "language": "vi", "show_sources": True})
    r = await w.client.get(f"/api/v1/widget/{made['widget_key']}/config")
    data = r.json()["data"]
    assert data["config"]["starters"] == ["Hours?", "Prices?"] and data["config"]["language"] == "vi"
    assert data["site_url"] == get_frontend_url()
    assert (await w.client.post(f"/api/v1/agents/{await w.agent()}/widget",
                                json={"config": {"logo_url": ""}})).json()["data"]["config"]["logo_url"] is None


def get_frontend_url() -> str:
    from app.config import get_settings
    return get_settings().FRONTEND_URL


async def test_sources_reach_visitors_only_if_the_owner_shows_them_and_only_their_titles(w):
    from app.models.chat import ChatMessage
    agent = await w.agent()
    made = await w.widget(agent)
    run = await w.visitor_run(agent, made["id"], status="success", result="Open 9 to 5.")
    async with w.factory() as db:
        await db.execute(update(ChatMessage).where(ChatMessage.run_id == run).values(sources=[
            {"id": "1", "title": "Opening hours.pdf", "snippet": "INTERNAL: staff code 4471", "kb_id": "k", "doc_id": "d"},
            {"id": "2", "title": "Our site", "url": "https://shop.example/hours", "snippet": "…"},
            {"id": "3", "title": "Intranet", "url": "http://intranet.local/x", "snippet": "…"},
            {"id": "4", "title": "Opening hours.pdf", "snippet": "again"},
        ]))
        await db.commit()
    answer = (await w.conversation(made["widget_key"])).json()["data"]["messages"][1]
    assert "sources" not in answer  # off by default
    await w.client.patch(f"/api/v1/agents/{agent}/widget", json={"config": {"show_sources": True}})
    r = await w.conversation(made["widget_key"])
    answer = r.json()["data"]["messages"][1]
    assert answer["sources"] == [{"title": "Opening hours.pdf"},
                                 {"title": "Our site", "url": "https://shop.example/hours"},
                                 {"title": "Intranet"}]
    assert "4471" not in r.text and "intranet.local" not in r.text and '"kb_id"' not in r.text


async def test_a_failed_answer_is_marked_so_the_page_says_it_in_its_language(w):
    agent = await w.agent()
    made = await w.widget(agent)
    await w.visitor_run(agent, made["id"], status="error", error_message="boom")
    answer = (await w.conversation(made["widget_key"])).json()["data"]["messages"][1]
    assert answer["failed"] is True and "boom" not in str(answer)


async def test_the_tab_counts_messages_conversations_and_visitors(w):
    agent = await w.agent()
    made = await w.widget(agent)
    await w.chat(made["widget_key"], visitor=VISITOR_A)
    await w.finish_all()
    await w.chat(made["widget_key"], visitor=VISITOR_A)
    await w.chat(made["widget_key"], visitor=VISITOR_B)
    # The owner's own chat with the agent is not a visitor's conversation.
    assert (await w.client.post(f"/api/v1/agents/{agent}/chat/sessions", json={})).status_code == 201
    data = (await w.client.get(f"/api/v1/agents/{agent}/widget")).json()["data"]
    assert (data["messages_today"], data["conversations"], data["visitors"]) == (3, 2, 2)


# ── C1: the visitor's thumbs up / down ───────────────────────


async def _rate(w: World, key: str, run_id: str, rating: int, visitor: str | None = VISITOR_A,
                headers: dict | None = EMBED) -> Any:
    h = {**(headers or {}), **({"X-Widget-Visitor": visitor} if visitor else {})}
    return await w.client.post(f"/api/v1/widget/{key}/rate", json={"run_id": run_id, "rating": rating}, headers=h)


async def test_a_visitor_rates_their_own_answer_and_the_owner_sees_it(w):
    from app.models.run import Run
    agent = await w.agent()
    made = await w.widget(agent)
    run = await w.visitor_run(agent, made["id"], status="success", result="Open 9 to 5.")
    assert (await _rate(w, made["widget_key"], run, -1)).status_code == 200
    answer = (await w.conversation(made["widget_key"])).json()["data"]["messages"][1]
    assert (answer["run_id"], answer["rating"]) == (run, -1)  # the page shows it again after a reload
    session = await w.session_of(made["id"])
    msgs = (await w.client.get(f"/api/v1/chat/sessions/{session.id}")).json()["data"]["messages"]
    assert msgs[1]["visitor_rating"] == -1 and msgs[1]["rating"] is None  # the owner's own rating is untouched
    assert (await _rate(w, made["widget_key"], run, 0)).status_code == 200  # taken back
    async with w.factory() as db:
        assert (await db.get(Run, run)).visitor_rating is None


async def test_a_visitor_cannot_rate_another_s_answer_an_unfinished_one_or_from_elsewhere(w):
    agent = await w.agent()
    made = await w.widget(agent)
    theirs = await w.visitor_run(agent, made["id"], VISITOR_B, status="success", result="x")
    pending = await w.visitor_run(agent, made["id"], VISITOR_A, status="running")
    owners = await w.new_run(agent, status="success")
    key = made["widget_key"]
    assert (await _rate(w, key, theirs, 1)).status_code == 404
    assert (await _rate(w, key, owners, 1)).status_code == 404
    r = await _rate(w, key, pending, 1)
    assert (r.status_code, r.json()["detail"]["code"]) == (400, "ANSWER_NOT_DONE")
    assert (await _rate(w, key, theirs, 1, visitor=VISITOR_B, headers={"origin": "https://evil.example"})).status_code == 403
    assert (await _rate(w, key, theirs, 1, visitor=None)).status_code == 400
    assert (await _rate(w, key, theirs, 5, visitor=VISITOR_B)).status_code == 422


async def test_auto_optimize_never_learns_from_a_visitors_rating(w):
    from app.core.optimize import collect
    agent = await w.agent()
    made = await w.widget(agent)
    run = await w.visitor_run(agent, made["id"], status="success", result="Open 9 to 5.")
    await _rate(w, made["widget_key"], run, -1)
    async with w.factory() as db:
        fix, keep = await collect._rated_runs(db, agent, w.users[0].id)
    assert run not in [i["run_id"] for i in fix + keep]
    # The owner's own rating of the same answer is what it learns from.
    r = await w.client.patch(f"/api/v1/runs/{run}/rating", json={"rating": 1})
    assert r.status_code == 200, r.text
    async with w.factory() as db:
        fix, keep = await collect._rated_runs(db, agent, w.users[0].id)
    assert [i["run_id"] for i in keep] == [run]
