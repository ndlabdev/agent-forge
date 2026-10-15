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


class World:
    def __init__(self, factory: async_sessionmaker, users: list[Any], client: AsyncClient, current: dict) -> None:
        self.factory, self.users, self.client, self.current = factory, users, client, current
        self.enqueued: list[str] = []

    def as_user(self, i: int) -> None:
        self.current["user"] = self.users[i]

    async def agent(self, owner: int = 0, org_id: str | None = None) -> str:
        from app.models.agent import Agent
        async with self.factory() as db:
            agent = Agent(user_id=self.users[owner].id, org_id=org_id, name=f"a{uuid.uuid4().hex[:4]}",
                          system_prompt="s", model_preference="gemini-3.5-flash-lite")
            db.add(agent)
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
        r = await self.client.post(f"/api/v1/agents/{agent_id}/webhooks/enable")
        assert r.status_code == 200, r.text
        if settings:
            r = await self.client.put(f"/api/v1/agents/{agent_id}/webhooks", json=settings)
            assert r.status_code == 200, r.text
        return r.json()["data"]

    async def trigger(self, token: str, task: str = "hello") -> Any:
        return await self.client.post(f"/api/v1/webhooks/{token}/trigger", json={"task": task})

    async def finished_run(self, agent_id: str, user: int, status: str = "success") -> tuple[Any, Any]:
        from app.models.agent import Agent
        from app.models.run import Run
        async with self.factory() as db:
            run = Run(agent_id=agent_id, user_id=self.users[user].id, task="t", status=status, result="answer",
                      completed_at=datetime.now(timezone.utc), duration_ms=5)
            db.add(run)
            await db.commit()
            agent = await db.get(Agent, agent_id)
        return run, agent

    async def callback(self, run: Any, agent: Any) -> None:
        from app.workers import tasks
        async with self.factory() as db:
            await tasks._send_webhook_callback(db, await db.merge(run), agent)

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
    monkeypatch.setattr(tasks, "_get_session_factory", lambda: factory)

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
    assert (delivery.success, delivery.status_code, delivery.error_message) == (True, 200, None)


async def test_the_old_way_of_pinning_fails_and_a_certificate_for_another_name_is_refused(w, endpoint):
    import httpx
    from app.core import webhooks
    # What callbacks did before: https://<ip> with a Host header — no SNI, cert checked against the IP.
    async with httpx.AsyncClient(verify=endpoint.ca_file) as client:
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
    assert on["is_active"] and on["trigger_token"]
    assert (await w.client.get(base)).json()["data"]["id"] == on["id"]


async def test_a_trigger_starts_a_run_as_the_webhooks_owner_marked_as_from_a_webhook(w):
    from app.models.run import Run
    agent = await w.agent()
    token = (await w.enable(agent))["trigger_token"]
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
    token = (await w.enable(agent))["trigger_token"]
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
    token = (await w.enable(agent))["trigger_token"]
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
    t2 = (await w.enable(personal))["trigger_token"]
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
