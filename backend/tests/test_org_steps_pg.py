"""Organization O4d (docs/ORG_PLAN.md L6): an organization's multi-step agent
runs any of its organization's agents as steps — the organization owns them,
whoever made them — but only ones whoever sets the steps may use; a personal
one, only its owner's own. On real Postgres; skipped unless TEST_PG_URL is set."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import update

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest.fixture(autouse=True)
def quiet(w, monkeypatch):
    from app.core import database, rate_limit
    app = w.client._transport.app
    for name in dir(rate_limit):
        if name.endswith("_rate_limit"):
            app.dependency_overrides[getattr(rate_limit, name)] = lambda: None
    monkeypatch.setattr(database, "AsyncSessionFactory", w.factory)


def _step(n: int, agent_id: str) -> dict:
    return {"step_number": n, "step_type": "agent", "agent_id": agent_id, "task_template": "{{input}}"}


async def _multi(w: World, who: int, steps: list[dict], org: bool) -> Any:
    w.as_user(who)
    return await w.client.post("/api/v1/agents", json={"name": "Flow", "pipeline": steps, "org_agent": org})


async def _share(w: World, org: str, agent: str, who: int, level: str) -> None:
    from app.models.agent_assignment import AgentAssignment
    async with w.factory() as db:
        db.add(AgentAssignment(org_id=org, agent_id=agent, user_id=w.users[who].id, level=level))
        await db.commit()


async def test_an_organizations_agent_runs_agents_its_people_made(w):
    org = await w.org(0, [1])
    made_by_member = await w.agent(owner=1, org_id=org)
    made_by_owner = await w.agent(owner=0, org_id=org)
    r = await _multi(w, 0, [_step(1, made_by_owner), _step(2, made_by_member)], org=True)
    assert r.status_code == 201, r.text  # before: only agents its maker had made
    assert [s["agent_name"] for s in r.json()["data"]["pipeline"]] != ["Unknown agent", "Unknown agent"]


async def test_only_agents_whoever_sets_the_steps_may_use(w):
    org = await w.org(0, [1])
    unshared = await w.agent(owner=0, org_id=org)
    mine = await w.agent(owner=1, org_id=org)  # a member makes it: they manage it
    r = await _multi(w, 1, [_step(1, mine), _step(2, unshared)], org=True)
    assert (r.status_code, r.json()["detail"]["code"]) == (400, "INVALID_STEP_AGENT")
    await _share(w, org, unshared, 1, "use")
    assert (await _multi(w, 1, [_step(1, mine), _step(2, unshared)], org=True)).status_code == 201


async def test_spaces_dont_mix(w):
    org = await w.org(0, [])
    org_agent, personal = await w.agent(owner=0, org_id=org), await w.agent(owner=0)
    assert (await _multi(w, 0, [_step(1, personal)], org=True)).json()["detail"]["code"] == "INVALID_STEP_AGENT"
    assert (await _multi(w, 0, [_step(1, org_agent)], org=False)).json()["detail"]["code"] == "INVALID_STEP_AGENT"
    other = await w.org(1, [])
    elsewhere = await w.agent(owner=1, org_id=other)
    assert (await _multi(w, 0, [_step(1, elsewhere)], org=True)).json()["detail"]["code"] == "INVALID_STEP_AGENT"


async def test_a_run_checks_again_by_the_same_rule(w):
    from app.models.agent import Agent
    from app.workers import pipeline_runner
    org = await w.org(0, [1])
    other = await w.org(2, [])
    by_member, elsewhere = await w.agent(owner=1, org_id=org), await w.agent(owner=2, org_id=other)
    flow = (await _multi(w, 0, [_step(1, by_member)], org=True)).json()["data"]["id"]
    async with w.factory() as db:
        agent = await db.get(Agent, flow)
    assert await pipeline_runner._steps_allowed(agent, [_step(1, by_member)]) is True
    assert await pipeline_runner._steps_allowed(agent, [_step(1, elsewhere)]) is False


async def test_an_agent_another_persons_flow_runs_isnt_deleted_from_under_it(w):
    org = await w.org(0, [1])
    by_member = await w.agent(owner=1, org_id=org)
    assert (await _multi(w, 0, [_step(1, by_member)], org=True)).status_code == 201
    w.as_user(1)  # who made it, and manages it
    r = await w.client.delete(f"/api/v1/agents/{by_member}")
    assert r.status_code in (400, 409), r.text


# ── Handing work to other agents (delegation): the same rule ──


async def _collab(w: World, who: int, coordinator: str, targets: list[str]) -> Any:
    w.as_user(who)
    return await w.client.put(f"/api/v1/agents/{coordinator}", json={
        "collaboration_config": {"enabled": True, "allowed_agent_ids": targets}})


async def test_a_coordinator_hands_work_only_within_its_space(w):
    org = await w.org(0, [1])
    coordinator = await w.agent(owner=0, org_id=org)
    by_member = await w.agent(owner=1, org_id=org)  # the organization's, made by someone else
    owners_personal = await w.agent(owner=0)
    assert (await _collab(w, 0, coordinator, [by_member])).status_code == 200, "its organization's agents"
    r = await _collab(w, 0, coordinator, [owners_personal])  # a person's agent inside its flow
    assert r.status_code == 404
    personal_coordinator = await w.agent(owner=0)
    r = await _collab(w, 0, personal_coordinator, [by_member])  # the organization's credits for a personal flow
    assert r.status_code == 404


async def test_the_run_and_the_tool_go_by_the_same_rule(w):
    """delegable() is what the coordinator's roster and the delegate tool check
    at run time: the coordinator's space, and agents whoever runs it may use."""
    from sqlalchemy import select
    from app.core.agent_access import delegable
    from app.models.agent import Agent
    org = await w.org(0, [1])
    coordinator = await w.agent(owner=0, org_id=org)
    unshared = await w.agent(owner=0, org_id=org)
    shared = await w.agent(owner=0, org_id=org)
    await _share(w, org, shared, 1, "use")
    members_own = await w.agent(owner=1)
    candidates = [unshared, shared, members_own, coordinator]
    async with w.factory() as db:
        for_member = set((await db.execute(select(Agent.id).where(
            Agent.id.in_(candidates), delegable(w.users[0].id, org, w.users[1].id)))).scalars().all())
        for_owner = set((await db.execute(select(Agent.id).where(
            Agent.id.in_(candidates), delegable(w.users[0].id, org, w.users[0].id)))).scalars().all())
        personal = set((await db.execute(select(Agent.id).where(
            Agent.id.in_(candidates), delegable(w.users[1].id, None, w.users[1].id)))).scalars().all())
    assert for_member == {shared}  # a member running it: only what is shared with them, of the organization
    assert for_owner == {unshared, shared, coordinator}  # never anyone's personal agent
    assert personal == {members_own}
