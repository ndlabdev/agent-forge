"""Agent webhooks on real Postgres: the trigger URL, callbacks to a real local
HTTPS endpoint (pinned IP, verified certificate), and whose webhook a run
belongs to. Skipped unless TEST_PG_URL is set."""

from __future__ import annotations

import hashlib
import hmac
import json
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
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from tests import _https_server

PG_URL = os.environ.get("TEST_PG_URL")
pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]

SECRET = "s3cret-0123456789abcdef"


@pytest.fixture(scope="module")
def migrated():
    backend = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=backend,
                   env={**os.environ, "DATABASE_URL": PG_URL}, check=True, capture_output=True)
    yield


@pytest.fixture()
def endpoint(monkeypatch):
    """https://hook.test:<port> → 127.0.0.1, with a certificate for hook.test from a test CA."""
    from app.tools import _ssrf
    ep = _https_server.start("hook.test")
    names = {"hook.test": "127.0.0.1", "other.test": "127.0.0.1"}

    async def check(url: str, *, allow_private: bool | None = None) -> str:
        from urllib.parse import urlparse
        host = urlparse(url).hostname or ""
        if host not in names:
            raise ValueError(f"Blocked: '{host}' resolves to a private/internal address")
        return names[host]
    monkeypatch.setattr(_ssrf, "check_ssrf", check)
    monkeypatch.setattr(_ssrf, "_SSL_VERIFY", ep.ca_file)
    yield ep
    ep.close()


def _token(webhook: dict) -> str:
    """The token in a just-made trigger URL (shown once)."""
    return webhook["trigger_url"].split("/webhooks/")[1].split("/")[0]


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
        self.deliveries_queued: list[tuple[str, int]] = []  # (delivery id, countdown)

    def as_user(self, i: int) -> None:
        self.current["user"] = self.users[i]

    async def agent(self, owner: int = 0, org_id: str | None = None) -> str:
        from app.models.agent import Agent
        async with self.factory() as db:
            agent = Agent(user_id=self.users[owner].id, org_id=org_id, name=f"a{uuid.uuid4().hex[:4]}",
                          system_prompt="s", model_preference="gemini-3.5-flash-lite")
            db.add(agent)
            await db.flush()
            await _maker_manages(db, agent)
            await db.commit()
        return agent.id

    async def org(self, owner: int, members: list[int], credits: int = 500, tier: str = "pro") -> str:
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

    async def assign(self, org_id: str, agent_id: str, user: int) -> None:
        from app.models.agent_assignment import AgentAssignment
        async with self.factory() as db:
            db.add(AgentAssignment(org_id=org_id, agent_id=agent_id, user_id=self.users[user].id))
            await db.commit()

    async def enable(self, agent_id: str, **settings: Any) -> dict:
        """Enable (the first time: the trigger URL, shown once) and save *settings*."""
        r = await self.client.post(f"/api/v1/agents/{agent_id}/webhooks/enable")
        assert r.status_code == 200, r.text
        made = r.json()["data"]
        if settings:
            r = await self.client.put(f"/api/v1/agents/{agent_id}/webhooks", json=settings)
            assert r.status_code == 200, r.text
        return {**r.json()["data"], "trigger_url": made["trigger_url"]}

    async def trigger(self, token: str, task: str = "hello", *, body: Any = None, **kw: Any) -> Any:
        return await self.client.post(f"/api/v1/webhooks/{token}/trigger",
                                      json=body if body is not None else {"task": task}, **kw)

    async def finished_run(self, agent_id: str, user: int, status: str = "success", **fields: Any) -> tuple[Any, Any]:
        from app.models.agent import Agent
        from app.models.run import Run
        async with self.factory() as db:
            run = Run(agent_id=agent_id, user_id=self.users[user].id, task="t", status=status,
                      completed_at=datetime.now(timezone.utc), duration_ms=5,
                      **{"result": "answer", **fields})
            db.add(run)
            await db.commit()
            agent = await db.get(Agent, agent_id)
        return run, agent

    async def callback(self, run: Any, agent: Any, chat_message_id: str | None = None, *, drain: bool = True) -> None:
        """The run ends (its callback is queued), then the queued deliveries are worked."""
        from app.workers import tasks
        async with self.factory() as db:
            await tasks.webhooks._send_webhook_callback(db, await db.merge(run), agent, chat_message_id)
        if drain:
            await self.drain()

    async def drain(self) -> list[str | None]:
        """Work the deliveries queued to run now; a retry queued for later
        (a countdown) stays queued — its time hasn't come."""
        from app.core import webhooks
        states = []
        while now := [q for q in self.deliveries_queued if q[1] == 0]:
            self.deliveries_queued.remove(now[0])
            states.append(await webhooks.deliver(now[0][0]))
        return states

    async def deliveries(self, agent_id: str) -> list[Any]:
        from app.models.agent_webhook import AgentWebhook
        from app.models.webhook_delivery import WebhookDelivery
        async with self.factory() as db:
            return list((await db.execute(select(WebhookDelivery).join(
                AgentWebhook, AgentWebhook.id == WebhookDelivery.webhook_id).where(
                AgentWebhook.agent_id == agent_id).order_by(WebhookDelivery.created_at))).scalars())


@pytest_asyncio.fixture()
async def w(migrated, monkeypatch):
    from app import create_app
    from app.api import deps
    from app.api.v1 import webhooks as webhooks_api
    from app.core.database import get_db, get_read_db
    from app.core.rate_limit import webhook_regenerate_rate_limit, webhook_test_rate_limit
    from app.models.user import User
    from app.workers import tasks

    engine = create_async_engine(PG_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as db:
        users = [User(email=f"{uuid.uuid4().hex[:10]}@hook.test", name=f"u{i}", tier="pro", credits=500,
                      is_active=True, is_verified=True) for i in range(3)]
        db.add_all(users)
        await db.commit()
    current = {"user": users[0]}

    async def _get_db():
        async with factory() as db:
            yield db

    async def no_limit(*_a: Any, **_kw: Any) -> None:  # the limiter needs Redis
        return None
    monkeypatch.setattr(webhooks_api, "check_rate_limit", no_limit)
    monkeypatch.setattr(tasks.infra, "_get_session_factory", lambda: factory)

    app = create_app()
    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[get_read_db] = _get_db
    app.dependency_overrides[deps.get_current_user] = lambda: current["user"]
    app.dependency_overrides[deps.get_current_user_or_api_key] = lambda: current["user"]
    app.dependency_overrides[webhook_test_rate_limit] = lambda: None
    app.dependency_overrides[webhook_regenerate_rate_limit] = lambda: None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            world = World(factory, users, client, current)
            monkeypatch.setattr(tasks.run_agent_task, "delay", world.enqueued.append)
            from app.core import webhooks

            async def enqueue(delivery_id: str, countdown: int = 0) -> None:
                world.deliveries_queued.append((delivery_id, countdown))
            monkeypatch.setattr(webhooks, "enqueue", enqueue)
            yield world
    finally:
        async with factory() as db:
            await db.execute(delete(User).where(User.id.in_([u.id for u in users])))
            await db.commit()
        await engine.dispose()


# ── Callbacks reach real HTTPS ───────────────────────────────


async def test_a_callback_reaches_https_through_the_checked_ip_with_the_certificate_verified(w, endpoint):
    agent = await w.agent()
    await w.enable(agent, callback_url=endpoint.url("hook.test"), callback_secret=SECRET)
    run, agent_row = await w.finished_run(agent, 0)
    await w.callback(run, agent_row)

    [got] = endpoint.received
    payload = json.loads(got.body)
    assert payload["run_id"] == run.id and payload["event"] == "run.success"
    assert got.headers["host"] == f"hook.test:{endpoint.port}"
    # Signed over the exact bytes received.
    assert got.headers["x-webhook-signature"] == hmac.new(SECRET.encode(), got.body, hashlib.sha256).hexdigest()
    [delivery] = await w.deliveries(agent)
    assert (delivery.success, delivery.status_code, delivery.error_message, delivery.state) == (True, 200, None, "done")


async def test_the_old_way_of_pinning_fails_and_a_certificate_for_another_name_is_refused(w, endpoint):
    import httpx
    from app.core import webhooks
    # What callbacks did before: https://<ip> with a Host header — no SNI, cert checked against the IP.
    import ssl
    async with httpx.AsyncClient(verify=ssl.create_default_context(cafile=endpoint.ca_file)) as client:
        with pytest.raises(httpx.ConnectError):
            await client.post(f"https://127.0.0.1:{endpoint.port}/hook", headers={"Host": "hook.test"}, content=b"{}")
    # Verification stays on: other.test reaches the same server, whose certificate is for hook.test.
    sent = await webhooks.post(endpoint.url("other.test"), b"{}", {})
    assert not sent.ok and sent.error.startswith("Connection failed") and endpoint.received == []
    blocked = await webhooks.post("https://internal.test/x", b"{}", {})
    assert (blocked.ok, blocked.error) == (False, "The URL is blocked by the security policy")


async def test_the_test_button_goes_the_way_a_real_callback_does(w, endpoint):
    agent = await w.agent()
    await w.enable(agent, callback_url=endpoint.url("hook.test"), callback_secret=SECRET)
    r = await w.client.post(f"/api/v1/agents/{agent}/webhooks/test", json={})
    data = r.json()["data"]
    assert (data["delivered"], data["status_code"], data["has_signature"]) == (True, 200, True)
    [got] = endpoint.received
    assert got.headers["x-webhook-signature"] == hmac.new(SECRET.encode(), got.body, hashlib.sha256).hexdigest()
    # A certificate the real callback would refuse fails the test too.
    r = await w.client.post(f"/api/v1/agents/{agent}/webhooks/test", json={"callback_url": endpoint.url("other.test")})
    assert r.json()["data"]["delivered"] is False


# ── Whose webhook ────────────────────────────────────────────


async def test_on_an_organizations_agent_each_member_gets_their_own_runs_only(w, endpoint):
    org = await w.org(0, [1, 2])
    agent = await w.agent(owner=0, org_id=org)
    for u in (1, 2):
        await w.assign(org, agent, u)
    w.as_user(0)
    await w.enable(agent, callback_url=endpoint.url("hook.test", "/owner"))
    w.as_user(1)
    await w.enable(agent, callback_url=endpoint.url("hook.test", "/one"))
    for user in (1, 0, 2):  # u2 has no webhook: nothing, and nothing breaks
        run, agent_row = await w.finished_run(agent, user)
        await w.callback(run, agent_row)
    assert [(r.path, json.loads(r.body)["run_id"]) for r in endpoint.received] == [
        ("/one", (await _runs(w, agent))[0]), ("/owner", (await _runs(w, agent))[1])]


async def _runs(w, agent_id: str) -> list[str]:
    from app.models.run import Run
    async with w.factory() as db:
        return list((await db.execute(select(Run.id).where(Run.agent_id == agent_id).order_by(Run.created_at))).scalars())


# ── The trigger URL ──────────────────────────────────────────


async def test_looking_at_the_tab_creates_nothing_and_enabling_does(w):
    agent = await w.agent()
    base = f"/api/v1/agents/{agent}/webhooks"
    assert (await w.client.get(base)).json()["data"] is None
    assert (await w.client.put(base, json={"events": ["success"]})).status_code == 404
    on = (await w.client.post(f"{base}/enable")).json()["data"]
    assert on["is_active"] and on["trigger_url"]
    assert (await w.client.get(base)).json()["data"]["id"] == on["id"]


async def test_a_trigger_starts_a_run_as_the_webhooks_owner_marked_as_from_a_webhook(w):
    from app.models.run import Run
    agent = await w.agent()
    token = _token(await w.enable(agent))
    r = await w.trigger(token, "summarize this")
    assert r.status_code == 201, r.text
    async with w.factory() as db:
        run = await db.get(Run, r.json()["data"]["id"])
    assert (run.user_id, run.task, run.origin) == (w.users[0].id, "summarize this", "webhook")
    assert w.enqueued == [run.id]
    assert (await w.trigger("not-a-token")).status_code == 404


async def test_a_trigger_of_someone_who_left_the_organization_starts_nothing(w):
    org = await w.org(0, [1])
    agent = await w.agent(owner=0, org_id=org)
    await w.assign(org, agent, 1)
    w.as_user(1)
    token = _token(await w.enable(agent))
    assert (await w.trigger(token)).status_code == 201
    # Unassigned without anything else: refused at the trigger.
    from app.models.agent_assignment import AgentAssignment
    async with w.factory() as db:
        await db.execute(delete(AgentAssignment).where(AgentAssignment.agent_id == agent))
        await db.commit()
    assert (await w.trigger(token)).status_code == 404
    # Leaving: the webhook itself is turned off.
    assert (await w.client.post("/api/v1/orgs/leave")).status_code == 200
    from app.models.agent_webhook import AgentWebhook
    async with w.factory() as db:
        assert (await db.execute(select(AgentWebhook.is_active).where(AgentWebhook.agent_id == agent))).scalar() is False


async def test_a_trigger_pays_from_the_pool_the_run_pays_from_and_needs_a_paid_plan(w):
    from app.models.organization import Organization
    from app.models.user import User
    org = await w.org(0, [], credits=0)
    agent = await w.agent(owner=0, org_id=org)
    token = _token(await w.enable(agent))
    # The owner has 500 credits of their own; the organization's pool is empty.
    r = await w.trigger(token)
    assert r.status_code == 402 and r.json()["detail"]["code"] == "INSUFFICIENT_CREDITS"
    async with w.factory() as db:
        await db.execute(update(Organization).where(Organization.id == org).values(credits=500, tier="free"))
        await db.commit()
    r = await w.trigger(token)
    assert r.status_code == 403 and r.json()["detail"]["code"] == "PLAN_REQUIRED"
    # A personal agent of someone now on Free.
    personal = await w.agent(owner=1)
    w.as_user(1)
    t2 = _token(await w.enable(personal))
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[1].id).values(tier="free"))
        await db.commit()
    assert (await w.trigger(t2)).status_code == 403


async def test_a_callback_url_that_is_blocked_or_does_not_resolve_is_refused_not_a_500(w, endpoint):
    agent = await w.agent()
    await w.enable(agent)
    r = await w.client.put(f"/api/v1/agents/{agent}/webhooks", json={"callback_url": "https://internal.test/x"})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "CALLBACK_URL_BLOCKED"
    r = await w.client.put(f"/api/v1/agents/{agent}/webhooks", json={"callback_url": "http://hook.test/x"})
    assert r.status_code == 422  # HTTPS only



# ── W1: what is sent, and that it arrives ────────────────────


def _verify(secret: str, header: str, body: bytes, tolerance: int = 300) -> bool:
    """What a receiver does with X-AgentForge-Signature (as documented)."""
    import time
    parts = dict(p.split("=", 1) for p in header.split(","))
    expected = hmac.new(secret.encode(), f"{parts['t']}.".encode() + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, parts["v1"]) and abs(time.time() - int(parts["t"])) <= tolerance


async def test_the_callback_carries_the_answer_and_a_timestamped_signature(w, endpoint):
    agent = await w.agent()
    await w.enable(agent, callback_url=endpoint.url("hook.test"), callback_secret=SECRET, events=["success", "error"])
    ok_run, agent_row = await w.finished_run(agent, 0, result="é" * 25_000, schedule_id=None)
    await w.callback(ok_run, agent_row)
    bad_run, _ = await w.finished_run(agent, 0, status="error", result=None, error_message="model down")
    await w.callback(bad_run, agent_row)

    first, second = endpoint.received
    p1, p2 = json.loads(first.body), json.loads(second.body)
    assert p1["version"] == 2 and p1["source"] == "api" and p1["user_id"] == w.users[0].id
    assert len(p1["result"]) == 20_000 and p1["result_truncated"] and p1["error"] is None
    assert p1["run_url"].endswith(f"/runs/{ok_run.id}")
    assert (p2["event"], p2["result"], p2["error"]) == ("run.error", None, "model down")
    for got in (first, second):
        assert _verify(SECRET, got.headers["x-agentforge-signature"], got.body)
        assert not _verify(SECRET, got.headers["x-agentforge-signature"], got.body + b" ")
    deliveries = await w.deliveries(agent)
    assert [d.id for d in deliveries] == [first.headers["x-agentforge-delivery"], second.headers["x-agentforge-delivery"]]


async def test_a_failing_endpoint_is_retried_with_the_same_delivery_id(w, endpoint):
    from app.models.webhook_delivery import WebhookDelivery
    endpoint.statuses = [503, 503, 200]
    agent = await w.agent()
    await w.enable(agent, callback_url=endpoint.url("hook.test"))
    run, agent_row = await w.finished_run(agent, 0)
    await w.callback(run, agent_row, drain=False)
    [(delivery_id, _)] = w.deliveries_queued
    from app.core import webhooks
    states = await w.drain()
    for wait in (60, 300):
        # Retried after the wait; trying before it does nothing.
        assert w.deliveries_queued == [(delivery_id, wait)]
        assert await webhooks.deliver(delivery_id) is None
        async with w.factory() as db:  # the wait is over
            await db.execute(update(WebhookDelivery).where(WebhookDelivery.id == delivery_id).values(
                next_attempt_at=datetime.now(timezone.utc)))
            await db.commit()
        w.deliveries_queued = [(delivery_id, 0)]
        states += await w.drain()
    assert states == ["retrying", "retrying", "done"] and w.deliveries_queued == []
    assert {r.headers["x-agentforge-delivery"] for r in endpoint.received} == {delivery_id}
    [d] = await w.deliveries(agent)
    assert (d.attempts, d.state, d.success) == (3, "done", True)


async def test_a_client_error_is_not_retried_and_twenty_failures_pause_the_callback(w, endpoint, monkeypatch):
    from app.core import webhooks
    from app.models.notification import Notification
    monkeypatch.setattr(webhooks, "MAX_FAILED_DELIVERIES", 3)
    endpoint.statuses = [410]
    agent = await w.agent()
    await w.enable(agent, callback_url=endpoint.url("hook.test"))
    for _ in range(4):
        run, agent_row = await w.finished_run(agent, 0)
        await w.callback(run, agent_row)
    # 3 delivered-and-refused (no retries), then paused: the 4th isn't even queued.
    assert len(endpoint.received) == 3
    assert [d.state for d in await w.deliveries(agent)] == ["failed"] * 3
    hook = (await w.client.get(f"/api/v1/agents/{agent}/webhooks")).json()["data"]
    assert hook["callback_paused_reason"].startswith("Paused after 3 failed deliveries")
    async with w.factory() as db:
        notes = (await db.execute(select(Notification).where(
            Notification.user_id == w.users[0].id, Notification.event == "webhook_paused"))).scalars().all()
    assert len(notes) == 1
    # Saving turns it back on.
    hook = (await w.client.put(f"/api/v1/agents/{agent}/webhooks", json={"events": ["success"]})).json()["data"]
    assert (hook["callback_paused_reason"], hook["consecutive_failures"]) == (None, 0)


async def test_which_runs_send_a_callback(w, endpoint):
    from app.models.run import Run
    agent = await w.agent()
    await w.enable(agent, callback_url=endpoint.url("hook.test"))
    chat_run, agent_row = await w.finished_run(agent, 0)
    await w.callback(chat_run, agent_row, chat_message_id="m1")       # chat: not by default
    parent, _ = await w.finished_run(agent, 0)
    child, _ = await w.finished_run(agent, 0, parent_run_id=parent.id)  # a step's / delegated run: never
    await w.callback(child, agent_row)
    widget, _ = await w.finished_run(agent, 0, origin="widget")
    await w.callback(widget, agent_row)
    assert [json.loads(r.body)["source"] for r in endpoint.received] == ["widget"]
    await w.client.put(f"/api/v1/agents/{agent}/webhooks", json={"sources": ["chat"]})
    await w.callback(chat_run, agent_row, chat_message_id="m1")
    assert [json.loads(r.body)["source"] for r in endpoint.received] == ["widget", "chat"]
    bad = await w.client.put(f"/api/v1/agents/{agent}/webhooks", json={"sources": ["email"]})
    assert bad.status_code == 422
    _ = Run


async def test_a_delivery_is_sent_once_however_many_workers_try(w, endpoint):
    import asyncio
    from app.core import webhooks
    agent = await w.agent()
    await w.enable(agent, callback_url=endpoint.url("hook.test"))
    run, agent_row = await w.finished_run(agent, 0)
    await w.callback(run, agent_row, drain=False)
    [(delivery_id, _)] = w.deliveries_queued
    states = await asyncio.gather(*(webhooks.deliver(delivery_id) for _ in range(5)))
    assert states.count("done") == 1 and states.count(None) == 4 and len(endpoint.received) == 1


async def test_the_sweep_picks_up_lost_deliveries_and_drops_old_ones(w, endpoint):
    from datetime import timedelta
    from app.core import webhooks
    from app.models.webhook_delivery import WebhookDelivery
    agent = await w.agent()
    await w.enable(agent, callback_url=endpoint.url("hook.test"))
    ids = []
    for _ in range(3):
        run, agent_row = await w.finished_run(agent, 0)
        await w.callback(run, agent_row, drain=False)
        ids.append(w.deliveries_queued.pop()[0])
    long_ago = datetime.now(timezone.utc) - timedelta(minutes=30)
    async with w.factory() as db:
        # 0: its worker died while sending · 1: never picked up · 2: done 40 days ago
        await db.execute(update(WebhookDelivery).where(WebhookDelivery.id == ids[0]).values(state="sending", created_at=long_ago))
        await db.execute(update(WebhookDelivery).where(WebhookDelivery.id == ids[1]).values(created_at=long_ago))
        await db.execute(update(WebhookDelivery).where(WebhookDelivery.id == ids[2]).values(
            state="done", created_at=datetime.now(timezone.utc) - timedelta(days=40)))
        await db.commit()
    assert await webhooks.sweep() == 2
    assert sorted(i for i, _ in w.deliveries_queued) == sorted(ids[:2])
    await w.drain()
    # Both sent; the 40-day-old one is gone.
    assert len(endpoint.received) == 2 and {d.id for d in await w.deliveries(agent)} == set(ids[:2])


async def test_resend_makes_a_new_delivery_of_the_same_run(w, endpoint):
    agent = await w.agent()
    await w.enable(agent, callback_url=endpoint.url("hook.test"))
    run, agent_row = await w.finished_run(agent, 0)
    await w.callback(run, agent_row)
    [first] = await w.deliveries(agent)
    url = f"/api/v1/agents/{agent}/webhooks/deliveries/{first.id}/resend"
    r = await w.client.post(url)
    assert r.status_code == 202
    await w.drain()
    assert [json.loads(x.body)["run_id"] for x in endpoint.received] == [run.id, run.id]
    assert len({x.headers["x-agentforge-delivery"] for x in endpoint.received}) == 2
    w.as_user(1)
    assert (await w.client.post(url)).status_code == 404


async def test_a_delivery_after_the_webhook_was_turned_off_is_not_sent(w, endpoint):
    agent = await w.agent()
    await w.enable(agent, callback_url=endpoint.url("hook.test"))
    run, agent_row = await w.finished_run(agent, 0)
    await w.callback(run, agent_row, drain=False)
    await w.client.put(f"/api/v1/agents/{agent}/webhooks", json={"is_active": False})
    assert await w.drain() == ["failed"] and endpoint.received == []



# ── W2: the trigger URL ──────────────────────────────────────


async def test_the_token_is_shown_once_and_kept_only_hashed(w):
    from app.core import webhooks
    from app.models.agent_webhook import AgentWebhook
    agent = await w.agent()
    made = await w.enable(agent)
    token = _token(made)
    seen = (await w.client.get(f"/api/v1/agents/{agent}/webhooks")).json()["data"]
    assert seen["trigger_url"] is None and seen["token_hint"] == token[-4:]
    async with w.factory() as db:
        hook = (await db.execute(select(AgentWebhook).where(AgentWebhook.agent_id == agent))).scalar_one()
    assert hook.trigger_token_hash == webhooks.token_hash(token) and not hasattr(hook, "trigger_token")
    # Enabling again doesn't show it again; Regenerate makes a new one and the old stops.
    again = (await w.client.post(f"/api/v1/agents/{agent}/webhooks/enable")).json()["data"]
    assert again["trigger_url"] is None
    new = (await w.client.post(f"/api/v1/agents/{agent}/webhooks/regenerate")).json()["data"]
    assert (await w.trigger(token)).status_code == 404
    assert (await w.trigger(_token(new))).status_code == 201


async def test_any_json_becomes_the_task_through_the_template(w):
    from app.models.run import Run
    agent = await w.agent()
    token = _token(await w.enable(agent))
    github = {"action": "opened", "pull_request": {"title": "Fix login", "labels": [{"name": "bug"}]}}
    # No template: the body's own "task", or nothing to run.
    r = await w.trigger(token, body=github)
    assert r.status_code == 422 and r.json()["detail"]["code"] == "NO_TASK"
    await w.client.put(f"/api/v1/agents/{agent}/webhooks", json={
        "task_template": "Review PR '{{payload.pull_request.title}}' ({{payload.pull_request.labels.0.name}})."})
    r = await w.trigger(token, body=github)
    assert r.status_code == 201, r.text
    async with w.factory() as db:
        run = await db.get(Run, r.json()["data"]["id"])
    assert run.task == "Review PR 'Fix login' (bug)."
    bad = await w.client.post(f"/api/v1/webhooks/{token}/trigger", content=b"not json")
    assert bad.status_code == 400 and bad.json()["detail"]["code"] == "INVALID_JSON"
    big = await w.client.post(f"/api/v1/webhooks/{token}/trigger", content=b'{"a":"' + b"x" * 70_000 + b'"}')
    assert big.status_code == 413


async def test_the_same_idempotency_key_makes_one_run(w):
    from app.models.organization import Organization
    from app.models.run import Run
    agent = await w.agent()
    token = _token(await w.enable(agent))
    first = await w.trigger(token, headers={"Idempotency-Key": "evt-1"})
    second = await w.trigger(token, headers={"Idempotency-Key": "evt-1"})
    other = await w.trigger(token, headers={"Idempotency-Key": "evt-2"})
    assert (first.status_code, second.status_code, other.status_code) == (201, 200, 201)
    assert second.json()["data"]["id"] == first.json()["data"]["id"] and second.json()["data"]["replayed"]
    assert other.json()["data"]["id"] != first.json()["data"]["id"]
    async with w.factory() as db:
        assert len((await db.execute(select(Run.id).where(Run.agent_id == agent))).all()) == 2
    # A refused run frees its key: once there are credits, the same key runs.
    org = await w.org(0, [], credits=0)
    org_agent = await w.agent(owner=0, org_id=org)
    t2 = _token(await w.enable(org_agent))
    assert (await w.trigger(t2, headers={"Idempotency-Key": "evt-9"})).status_code == 402
    async with w.factory() as db:
        await db.execute(update(Organization).where(Organization.id == org).values(credits=100))
        await db.commit()
    assert (await w.trigger(t2, headers={"Idempotency-Key": "evt-9"})).status_code == 201


async def test_wait_returns_the_answer_when_the_run_ends_in_time(w, monkeypatch):
    import asyncio
    from app.api.v1 import webhooks as webhooks_api
    from app.models.run import Run
    monkeypatch.setattr(webhooks_api, "WAIT_POLL_SECONDS", 0.2)
    agent = await w.agent()
    token = _token(await w.enable(agent, return_result=True))

    async def finish_soon() -> None:
        while not w.enqueued:
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.3)
        async with w.factory() as db:
            await db.execute(update(Run).where(Run.id == w.enqueued[-1]).values(status="success", result="42"))
            await db.commit()
    done, r = await asyncio.gather(finish_soon(), w.trigger(token, params={"wait": 5}))
    assert r.status_code == 200 and (r.json()["data"]["status"], r.json()["data"]["result"]) == ("success", "42")
    # Not over within the wait: 202 with the run, to look up later.
    r = await w.trigger(token, params={"wait": 1})
    assert r.status_code == 202 and r.json()["data"]["status"] == "pending"
    assert (await w.trigger(token, params={"wait": 31})).status_code == 422



# ── Found in the quality pass ────────────────────────────────


async def test_idempotency_keys_are_kept_in_the_database_and_recover(w):
    """A key being made blocks (409); one whose request died is taken over after
    2 minutes; one past its day starts afresh; the sweep drops old ones."""
    from datetime import timedelta
    from app.core import webhooks
    from app.models.run import Run
    from app.models.webhook_trigger_key import WebhookTriggerKey as Key
    agent = await w.agent()
    made = await w.enable(agent)
    token, hook_id = _token(made), made["id"]
    key_hash = hashlib.sha256(b"evt").hexdigest()

    async def set_key(**values):
        async with w.factory() as db:
            await db.execute(update(Key).where(Key.webhook_id == hook_id, Key.key_hash == key_hash).values(**values))
            await db.commit()

    async with w.factory() as db:  # another request is making the run right now
        db.add(Key(webhook_id=hook_id, key_hash=key_hash))
        await db.commit()
    r = await w.trigger(token, headers={"Idempotency-Key": "evt"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "IN_PROGRESS"
    # Its request died: 3 minutes later the key is taken over.
    await set_key(created_at=datetime.now(timezone.utc) - timedelta(minutes=3))
    first = await w.trigger(token, headers={"Idempotency-Key": "evt"})
    assert first.status_code == 201
    assert (await w.trigger(token, headers={"Idempotency-Key": "evt"})).json()["data"]["id"] == first.json()["data"]["id"]
    # Past its day: a new run.
    await set_key(created_at=datetime.now(timezone.utc) - timedelta(hours=25))
    later = await w.trigger(token, headers={"Idempotency-Key": "evt"})
    assert later.status_code == 201 and later.json()["data"]["id"] != first.json()["data"]["id"]
    # The key itself isn't stored; the sweep drops it after a day.
    async with w.factory() as db:
        rows = (await db.execute(select(Key).where(Key.webhook_id == hook_id))).scalars().all()
    assert [r.key_hash for r in rows] == [key_hash]
    await set_key(created_at=datetime.now(timezone.utc) - timedelta(hours=25))
    await webhooks.sweep()
    async with w.factory() as db:
        assert (await db.execute(select(Key).where(Key.webhook_id == hook_id))).first() is None
    _ = Run


async def test_nothing_is_sent_for_a_deleted_agent_or_a_closed_account(w, endpoint):
    from app.models.agent import Agent
    from app.models.user import User
    for gone in ("agent", "owner"):
        agent = await w.agent()
        await w.enable(agent, callback_url=endpoint.url("hook.test"))
        run, agent_row = await w.finished_run(agent, 0)
        await w.callback(run, agent_row, drain=False)
        async with w.factory() as db:
            if gone == "agent":
                await db.execute(update(Agent).where(Agent.id == agent).values(is_active=False))
            else:
                await db.execute(update(User).where(User.id == w.users[0].id).values(is_active=False))
            await db.commit()
        assert await w.drain() == ["failed"]
        async with w.factory() as db:
            await db.execute(update(User).where(User.id == w.users[0].id).values(is_active=True))
            await db.commit()
    assert endpoint.received == []


async def test_the_admin_list_counts_failed_deliveries_not_ones_on_their_way(w, endpoint):
    from app.api import deps
    from app.models.webhook_delivery import WebhookDelivery
    endpoint.statuses = [503]
    agent = await w.agent()
    hook = await w.enable(agent, callback_url=endpoint.url("hook.test"))
    run, agent_row = await w.finished_run(agent, 0)
    await w.callback(run, agent_row)  # 503 → retrying, on its way
    async with w.factory() as db:
        db.add(WebhookDelivery(webhook_id=hook["id"], run_id=run.id, event="run.success", url="https://x",
                               state="failed", success=False))
        await db.commit()
    app = w.client._transport.app  # type: ignore[attr-defined]
    app.dependency_overrides[deps.require_admin] = lambda: w.users[0]
    try:
        rows = (await w.client.get("/api/v1/admin/webhooks", params={"owner_email": w.users[0].email})).json()["data"]
    finally:
        app.dependency_overrides.pop(deps.require_admin, None)
    [row] = [r for r in rows if r["id"] == hook["id"]]
    assert row["recent_failures"] == 1



async def test_a_caller_gets_no_answer_unless_the_owner_allows_it(w):
    from app.models.run import Run
    agent = await w.agent()
    token = _token(await w.enable(agent))
    # ?wait asks for the answer: refused while answers aren't returned.
    r = await w.trigger(token, params={"wait": 5})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "ANSWERS_NOT_RETURNED"
    first = await w.trigger(token, task="secret question", headers={"Idempotency-Key": "a"})
    run_id = first.json()["data"]["id"]
    async with w.factory() as db:
        await db.execute(update(Run).where(Run.id == run_id).values(
            status="success", result="the secret answer", output={"x": 1}, steps=[{"n": 1}]))
        await db.commit()
    # A replay of a finished run: still only that a run started.
    again = await w.trigger(token, task="secret question", headers={"Idempotency-Key": "a"})
    for body in (first.json()["data"], again.json()["data"]):
        assert set(body) == {"id", "agent_id", "status", "created_at", "agent_name", "replayed"}
    assert "secret" not in again.text
    # Allowed: the answer comes back.
    await w.client.put(f"/api/v1/agents/{agent}/webhooks", json={"return_result": True})
    again = await w.trigger(token, task="secret question", headers={"Idempotency-Key": "a"})
    assert again.json()["data"]["result"] == "the secret answer"



async def test_two_requests_with_the_same_key_at_once_make_one_run(w):
    import asyncio
    from app.models.run import Run
    agent = await w.agent()
    token = _token(await w.enable(agent))
    answers = await asyncio.gather(*(w.trigger(token, headers={"Idempotency-Key": "same"}) for _ in range(5)))
    codes = sorted(a.status_code for a in answers)
    assert codes.count(201) == 1 and set(codes) <= {200, 201, 409}, codes
    async with w.factory() as db:
        assert len((await db.execute(select(Run.id).where(Run.agent_id == agent))).all()) == 1


# ── I2: an organization's owner and members' webhooks ────────


async def test_the_organizations_owner_sees_and_turns_off_members_webhooks_but_never_on(w, endpoint):
    from app.models.notification import Notification
    org = await w.org(0, [1, 2])
    agent = await w.agent(owner=0, org_id=org)
    for u in (1, 2):
        await w.assign(org, agent, u)
    w.as_user(1)
    member = await w.enable(agent, callback_url=endpoint.url("hook.test", "/x?token=secret"))
    token = _token(member)
    base = f"/api/v1/agents/{agent}/webhooks"

    w.as_user(0)
    listed = (await w.client.get(f"{base}/members")).json()
    assert listed["meta"]["can_manage"] is True
    [row] = listed["data"]
    assert (row["id"], row["owner_name"], row["callback_host"], row["is_active"]) == (member["id"], "u1", "hook.test", True)
    assert "secret" not in json.dumps(listed)  # the URL (and what it carries) isn't shown
    r = await w.client.post(f"{base}/{member['id']}/disable")
    assert r.status_code == 200
    assert (await w.trigger(token)).status_code == 404  # its URL starts nothing now
    async with w.factory() as db:
        [note] = (await db.execute(select(Notification).where(
            Notification.user_id == w.users[1].id, Notification.event == "webhook_disabled"))).scalars().all()
    assert "turned off" in note.title
    # The owner can't turn it back on (it runs as the member); the member can.
    assert (await w.client.post(f"{base}/enable")).json()["data"]["id"] != member["id"]  # their own, not the member's
    w.as_user(1)
    assert (await w.client.post(f"{base}/enable")).json()["data"]["is_active"] is True

    # A member sees no one's, and can't turn anyone's off.
    w.as_user(2)
    assert (await w.client.get(f"{base}/members")).json() == {"status": "success", "data": [], "meta": {"can_manage": False}}
    r = await w.client.post(f"{base}/{member['id']}/disable")
    assert (r.status_code, r.json()["detail"]["need"]) == (403, "manage")  # says what it takes
    # Outside the organization: the agent isn't theirs at all.
    personal = await w.agent(owner=2)
    assert (await w.client.post(f"/api/v1/agents/{personal}/webhooks/{member['id']}/disable")).status_code == 404


async def test_enabling_on_an_organizations_agent_goes_by_the_organizations_plan(w):
    # A Pro member, a Free organization: no webhook on its agents (its runs couldn't use one).
    org = await w.org(0, [], tier="free")
    agent = await w.agent(owner=0, org_id=org)
    r = await w.client.post(f"/api/v1/agents/{agent}/webhooks/enable")
    assert r.status_code == 403 and r.json()["detail"]["code"] == "PLAN_REQUIRED"
    # Their personal agent: their own plan.
    assert (await w.client.post(f"/api/v1/agents/{await w.agent(owner=0)}/webhooks/enable")).status_code == 200
