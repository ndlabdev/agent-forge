"""Approval API (detail, run filter, decide → resume) and approval push payloads.

API tests use in-memory SQLite with dependency overrides (same approach as
test_reviews_integration). Celery and Redis are replaced with recorders.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.deps import get_current_user, get_current_user_or_api_key
from app.core.database import Base, get_db
from app.models.agent import Agent
from app.models.approval_request import ApprovalRequest
from app.models.run import Run, RunStatus
from app.models.user import User
from app.workers import tasks

engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)


@event.listens_for(engine.sync_engine, "connect")
def _fk_on(dbapi_conn, _):
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


OWNER_ID = str(uuid.uuid4())
OTHER_ID = str(uuid.uuid4())


def _user(uid: str) -> User:
    return User(id=uid, email=f"{uid[:8]}@example.com", name="U", tier="pro", credits=10,
                is_active=True, is_admin=False, is_verified=True)


@pytest_asyncio.fixture(scope="module", autouse=True)
async def _tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


@pytest_asyncio.fixture()
async def db() -> AsyncGenerator[AsyncSession, None]:
    async with engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)
        session.add_all([_user(OWNER_ID), _user(OTHER_ID)])
        await session.flush()
        yield session
        await session.close()
        await trans.rollback()


async def _paused_run(db: AsyncSession, *, run_status: str = RunStatus.WAITING_APPROVAL,
                      asked_ago: timedelta | None = None) -> tuple[Run, ApprovalRequest]:
    agent = Agent(user_id=OWNER_ID, name="Mailer", system_prompt="s")
    db.add(agent)
    await db.flush()
    run = Run(agent_id=agent.id, user_id=OWNER_ID, task="Send the weekly report", status=run_status)
    db.add(run)
    await db.flush()
    ap = ApprovalRequest(run_id=run.id, user_id=OWNER_ID, agent_id=agent.id, step=2,
                         tool_name="email_send", tool_input={"to": "a@b.c"}, timeout_seconds=7200)
    if asked_ago is not None:
        ap.created_at = datetime.now(timezone.utc) - asked_ago
    db.add(ap)
    await db.flush()
    return run, ap


@pytest_asyncio.fixture()
async def client(db: AsyncSession, monkeypatch) -> AsyncGenerator[tuple[AsyncClient, dict], None]:
    from app import create_app
    from app.api.v1 import approvals as approvals_mod

    app = create_app()
    current = {"user": _user(OWNER_ID)}

    async def _get_db():
        yield db

    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[get_current_user] = lambda: current["user"]
    app.dependency_overrides[get_current_user_or_api_key] = lambda: current["user"]  # routes taking API keys

    calls: dict = {"enqueued": [], "published": []}
    monkeypatch.setattr(tasks.resume_agent_run_task, "delay", lambda run_id: calls["enqueued"].append(run_id))

    class _Redis:
        async def publish(self, channel, message):
            calls["published"].append((channel, message))

    async def _get_redis():
        return _Redis()

    monkeypatch.setattr(approvals_mod, "get_redis", _get_redis)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac, {"calls": calls, "current": current}
    app.dependency_overrides.clear()


@pytest.mark.asyncio
class TestApprovalDetail:
    async def test_returns_context_and_expiry(self, client, db):
        ac, _ = client
        run, ap = await _paused_run(db)
        r = await ac.get(f"/api/v1/approvals/{ap.id}")
        assert r.status_code == 200
        d = r.json()["data"]
        assert d["agent_name"] == "Mailer"
        assert d["run_task"] == "Send the weekly report"
        assert d["run_status"] == RunStatus.WAITING_APPROVAL
        created = datetime.fromisoformat(d["created_at"])
        assert datetime.fromisoformat(d["expires_at"]) - created == timedelta(seconds=7200)

    async def test_other_users_approval_is_404(self, client, db):
        ac, ctx = client
        _, ap = await _paused_run(db)
        ctx["current"]["user"] = _user(OTHER_ID)
        assert (await ac.get(f"/api/v1/approvals/{ap.id}")).status_code == 404

    async def test_count_route_not_shadowed(self, client, db):
        ac, _ = client
        await _paused_run(db)
        r = await ac.get("/api/v1/approvals/count")
        assert r.status_code == 200 and r.json()["data"]["count"] == 1

    async def test_list_filtered_by_run(self, client, db):
        ac, _ = client
        run, ap = await _paused_run(db)
        await _paused_run(db)  # another run's approval
        r = await ac.get("/api/v1/approvals", params={"run_id": run.id})
        assert [a["id"] for a in r.json()["data"]] == [ap.id]
        assert r.json()["data"][0]["agent_name"] == "Mailer"  # the card says whose agent asks


    async def test_a_runs_list_includes_the_approvals_of_runs_it_started(self, client, db):
        # A step of a multi-step agent (or a helper agent) waits inline; the chat
        # following the root run asks for it by the root's id.
        ac, _ = client
        root, _root_ap = await _paused_run(db)
        child = Run(agent_id=root.agent_id, user_id=OWNER_ID, task="send", status=RunStatus.RUNNING,
                    parent_run_id=root.id, root_run_id=root.id)
        db.add(child)
        await db.flush()
        child_ap = ApprovalRequest(run_id=child.id, user_id=OWNER_ID, agent_id=root.agent_id, step=1,
                                   tool_name="email_send", tool_input={"to": "a@b.c"}, timeout_seconds=3600)
        db.add(child_ap)
        _other, other_ap = await _paused_run(db)
        await db.flush()
        r = await ac.get("/api/v1/approvals", params={"run_id": root.id})
        ids = {a["id"] for a in r.json()["data"]}
        assert child_ap.id in ids and other_ap.id not in ids
        r = await ac.get("/api/v1/approvals", params={"run_id": child.id})
        assert [a["id"] for a in r.json()["data"]] == [child_ap.id]


@pytest.mark.asyncio
class TestDecide:
    async def test_paused_run_enqueues_resume_not_pubsub(self, client, db):
        ac, ctx = client
        run, ap = await _paused_run(db)
        r = await ac.post(f"/api/v1/approvals/{ap.id}/decide", json={"action": "approve"})
        assert r.status_code == 200 and r.json()["data"]["status"] == "approved"
        assert ctx["calls"]["enqueued"] == [run.id]
        assert ctx["calls"]["published"] == []

    async def test_inline_waiting_run_gets_pubsub(self, client, db):
        ac, ctx = client
        run, ap = await _paused_run(db, run_status=RunStatus.RUNNING)
        r = await ac.post(f"/api/v1/approvals/{ap.id}/decide", json={"action": "reject"})
        assert r.status_code == 200
        assert ctx["calls"]["enqueued"] == []
        assert ctx["calls"]["published"] == [(f"approval:{run.id}:{ap.id}", "rejected")]

    async def test_past_its_deadline_it_is_expired_not_approved(self, client, db):
        ac, ctx = client
        run, ap = await _paused_run(db, asked_ago=timedelta(hours=3))  # a two-hour wait
        r = await ac.post(f"/api/v1/approvals/{ap.id}/decide", json={"action": "approve"})
        assert r.status_code == 400 and r.json()["detail"]["code"] == "APPROVAL_EXPIRED"
        await db.refresh(ap)
        assert ap.status == "expired" and ap.decided_by is None
        assert ctx["calls"]["enqueued"] == [run.id]  # the paused run goes on without the tool
        assert ctx["calls"]["published"] == []

    async def test_a_run_that_has_ended_no_longer_waits(self, client, db):
        # An inline wait whose worker died: the run ended, its approval stayed pending.
        ac, ctx = client
        _, ap = await _paused_run(db, run_status=RunStatus.TIMEOUT)
        r = await ac.post(f"/api/v1/approvals/{ap.id}/decide", json={"action": "approve"})
        assert r.status_code == 400 and r.json()["detail"]["code"] == "APPROVAL_EXPIRED"
        await db.refresh(ap)
        assert ap.status == "expired"
        assert ctx["calls"] == {"enqueued": [], "published": []}

    async def test_second_decision_rejected(self, client, db):
        ac, _ = client
        _, ap = await _paused_run(db)
        assert (await ac.post(f"/api/v1/approvals/{ap.id}/decide", json={"action": "approve"})).status_code == 200
        r = await ac.post(f"/api/v1/approvals/{ap.id}/decide", json={"action": "reject"})
        assert r.status_code == 400 and r.json()["detail"]["code"] == "ALREADY_DECIDED"


# ── Push payloads ────────────────────────────────────────────


class _SubsDB:
    def __init__(self, subs):
        self.subs = subs

    async def execute(self, *_a, **_kw):
        return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: self.subs))

    async def commit(self):
        pass


@pytest.fixture
def push_capture(monkeypatch):
    """Record Web Push payloads. A stub pywebpush module is installed so the
    test needs neither the library nor a push service."""
    import sys
    import types as _types

    sent: list[dict] = []
    stub = _types.ModuleType("pywebpush")
    stub.webpush = lambda **kw: sent.append(json.loads(kw["data"]))
    stub.WebPushException = type("WebPushException", (Exception,), {})
    monkeypatch.setitem(sys.modules, "pywebpush", stub)
    monkeypatch.setattr(tasks.infra.settings, "VAPID_PRIVATE_KEY", "priv")
    monkeypatch.setattr(tasks.infra.settings, "VAPID_PUBLIC_KEY", "pub")
    return sent


_SUB = SimpleNamespace(id="s1", endpoint="https://push.example/1", p256dh="k", auth="a")


@pytest.mark.asyncio
class TestPushPayloads:
    async def test_run_push_keeps_previous_shape(self, push_capture):
        await tasks.notifications._send_web_push(_SubsDB([_SUB]), "u1", "Done", "body", "run-1")
        assert push_capture == [{
            "title": "Done", "body": "body", "run_id": "run-1",
            "url": "/runs/run-1", "tag": "run-1", "require_interaction": False,
        }]

    async def test_approval_push_opens_review_page_and_sticks(self, push_capture, monkeypatch):
        published = []

        class _Conn:
            async def publish(self, channel, message):
                published.append((channel, json.loads(message)))

        async def _get_redis():
            return _Conn()

        monkeypatch.setattr(tasks.infra, "_get_redis", _get_redis)
        await tasks.notifications._notify_approval_needed(
            _SubsDB([_SUB]), user_id="u1", agent_name="Mailer", run_id="run-1",
            approval_id="ap-1", tool_name="email_send", notification_id="n-1",
        )
        assert len(push_capture) == 1
        p = push_capture[0]
        assert p["url"] == "/approvals/ap-1"
        assert p["tag"] == "approval-ap-1"
        assert p["require_interaction"] is True
        assert "email_send" in p["title"]
        # The bell hears of it when its Notification is committed (core/notify; tests/test_notify_pg.py).
        assert published == []

    async def test_notify_never_raises(self, monkeypatch):
        async def boom(*_a, **_kw):
            raise RuntimeError("redis down")

        monkeypatch.setattr(tasks.infra, "_get_redis", boom)
        monkeypatch.setattr(tasks.notifications, "_send_web_push", boom)
        await tasks.notifications._notify_approval_needed(
            _SubsDB([]), user_id="u1", agent_name="A", run_id="r", approval_id="a",
            tool_name="t", notification_id="n",
        )


# ── What a stored tool call may show (core/engine._sanitize_tool_input) ──


def test_credentials_in_tool_input_are_hidden_also_in_lists():
    from app.core.engine.redaction import _sanitize_tool_input
    out = _sanitize_tool_input({
        "webhook_url": "https://hooks.slack.com/services/T0/B0/x", "message": "hi",
        "service_account_key": "{\"private_key\": \"-----BEGIN\"}", "presigned_url": "https://s3/x?X-Amz-Signature=s",
        "headers": {"Authorization": "Bearer t", "Accept": "json"},
        "items": [{"token": "t1", "id": 1}, "plain", [{"password": "p"}]],
    })
    assert out["webhook_url"] == out["service_account_key"] == out["presigned_url"] == "***REDACTED***"
    assert out["message"] == "hi"
    assert out["headers"] == {"Authorization": "***REDACTED***", "Accept": "json"}
    assert out["items"] == [{"token": "***REDACTED***", "id": 1}, "plain", [{"password": "***REDACTED***"}]]
