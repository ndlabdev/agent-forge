"""Which plan an agent's Pro features go by: its organization's (while
active), else the person's own (core/agent_access.plan_of) — the same in the
API the agent page reads and in every feature's own check. Skipped unless
TEST_PG_URL is set."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import update

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]

SUITE = {"name": "s", "cases": [{"input": "hi", "assertions": [{"type": "contains", "value": "hi"}]}]}


async def _tier(w: World, user: int, tier: str) -> None:
    from app.models.user import User
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[user].id).values(tier=tier))
        await db.commit()
    w.users[user].tier = tier


async def _org_tier(w: World, org_id: str, tier: str) -> None:
    from app.models.organization import Organization
    async with w.factory() as db:
        await db.execute(update(Organization).where(Organization.id == org_id).values(tier=tier))
        await db.commit()


@pytest.fixture()
def no_limits(monkeypatch):
    from app.api.v1 import eval_harness

    async def no_limit(*_a: Any, **_kw: Any) -> None:  # the limiter needs Redis
        return None
    monkeypatch.setattr(eval_harness, "check_rate_limit", no_limit)


async def _plan(w: World, agent: str) -> str:
    r = await w.client.get(f"/api/v1/agents/{agent}")
    assert r.status_code == 200, r.text
    return r.json()["data"]["plan"]


async def test_the_agent_page_is_told_the_plan_its_features_go_by(w):
    personal = await w.agent()
    assert await _plan(w, personal) == "pro"
    org = await w.org(0, [1], tier="business")
    w.as_user(1)
    await _tier(w, 1, "free")
    member_agent = await w.agent(owner=1, org_id=org)
    # A Free member of a Business organization: its agents go by Business.
    assert await _plan(w, member_agent) == "business"
    # The organization on Free: its agents are Free, whatever the person's plan.
    w.as_user(0)
    org_agent = await w.agent(owner=0, org_id=org)
    await _org_tier(w, org, "free")
    assert await _plan(w, org_agent) == "free"


async def test_evals_go_by_the_agents_plan(w, no_limits):
    org = await w.org(0, [1], tier="pro")
    await _tier(w, 1, "free")
    w.as_user(1)
    agent = await w.agent(owner=1, org_id=org)
    r = await w.client.post(f"/api/v1/agents/{agent}/eval-suites", json=SUITE)
    assert r.status_code == 201, r.text  # before: 403, the member being on Free
    suite = r.json()["data"]["id"]
    # A Pro person's agent in a Free organization: refused, and so is a run.
    w.as_user(0)
    org_agent = await w.agent(owner=0, org_id=org)
    r = await w.client.post(f"/api/v1/agents/{org_agent}/eval-suites", json=SUITE)
    assert r.status_code == 201, r.text
    org_suite = r.json()["data"]["id"]
    await _org_tier(w, org, "free")
    assert (await w.client.post(f"/api/v1/agents/{org_agent}/eval-suites", json=SUITE)).status_code == 403
    r = await w.client.post(f"/api/v1/agents/{org_agent}/eval-suites/{org_suite}/run", json={})
    assert r.status_code == 403, r.text
    # A personal agent of a Free person: refused, as before.
    w.as_user(1)
    personal = await w.agent(owner=1)
    assert (await w.client.post(f"/api/v1/agents/{personal}/eval-suites", json=SUITE)).status_code == 403
    assert suite


async def test_connect_goes_by_the_agents_plan(w):
    org = await w.org(0, [1], tier="pro")
    await _tier(w, 1, "free")
    w.as_user(1)
    agent = await w.agent(owner=1, org_id=org)
    body = {"mcp": True, "a2a": False}
    r = await w.client.put(f"/api/v1/agents/{agent}/interop", json=body)
    assert r.status_code == 200, r.text  # before: 403 for a Free member
    personal = await w.agent(owner=1)
    r = await w.client.put(f"/api/v1/agents/{personal}/interop", json=body)
    assert (r.status_code, r.json()["detail"]["code"]) == (403, "PLAN")


async def test_evals_that_run_after_a_save_go_by_the_agents_plan(w, no_limits, monkeypatch):
    from app.models.agent import Agent
    from app.models.notification import Notification
    from app.workers import eval_runner, tasks
    from sqlalchemy import select
    monkeypatch.setattr(tasks.run_eval_task, "delay", lambda *_a: None)
    org = await w.org(0, [1], tier="pro")
    await _tier(w, 1, "free")
    w.as_user(1)
    agent = await w.agent(owner=1, org_id=org)
    r = await w.client.post(f"/api/v1/agents/{agent}/eval-suites", json={**SUITE, "auto_run": True})
    assert r.status_code == 201, r.text
    async with w.factory() as db:
        version = (await db.get(Agent, agent)).version
    assert await eval_runner.auto_run(agent, version) == 1  # before: skipped, the member being on Free
    # The organization on Free: skipped, silently (no notice on every save).
    await _org_tier(w, org, "free")
    assert await eval_runner.auto_run(agent, version) == 0
    async with w.factory() as db:
        notices = (await db.execute(select(Notification).where(
            Notification.user_id == w.users[1].id, Notification.event == "eval_failed"))).scalars().all()
    assert notices == []
