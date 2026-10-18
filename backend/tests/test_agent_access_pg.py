"""Who may still use an agent: having made an organization's agent gives
nothing once you have left the organization (core/agent_access.own_agents,
used by get_owned_agent and every list or check of "your" agents)."""

from __future__ import annotations

import pytest
from sqlalchemy import delete

from tests.test_webhooks_pg import endpoint, migrated, w  # noqa: F401  (fixtures)

pytestmark = pytest.mark.asyncio


async def _leave(w, org: str, user: int) -> None:
    from app.models.org_member import OrgMember
    async with w.factory() as db:
        await db.execute(delete(OrgMember).where(OrgMember.org_id == org, OrgMember.user_id == w.users[user].id))
        await db.commit()


async def test_someone_who_made_an_organizations_agent_loses_it_on_leaving(w):
    from app.core.rate_limit import run_rate_limit
    w.client._transport.app.dependency_overrides[run_rate_limit] = lambda: None  # the limiter needs Redis
    org = await w.org(0, [1])
    made = await w.agent(owner=1, org_id=org)        # an organization's agent u1 made
    personal = await w.agent(owner=1)                 # u1's own
    w.as_user(1)
    assert (await w.client.get(f"/api/v1/agents/{made}")).status_code == 200
    listed = {a["id"] for a in (await w.client.get("/api/v1/agents")).json()["data"]}
    assert {made, personal} <= listed

    w.as_user(0)
    assert (await w.client.delete(f"/api/v1/orgs/members/{w.users[1].id}")).status_code == 204
    w.users[1].active_org_id = None
    w.as_user(1)
    for method, path, body in [("GET", f"/api/v1/agents/{made}", None),
                               ("PUT", f"/api/v1/agents/{made}", {"name": "mine now"}),
                               ("POST", f"/api/v1/agents/{made}/run", {"task": "hi"}),
                               ("GET", f"/api/v1/agents/{made}/schedules", None)]:
        r = await w.client.request(method, path, json=body)
        assert r.status_code == 404, (method, path, r.status_code)
    listed = {a["id"] for a in (await w.client.get("/api/v1/agents")).json()["data"]}
    assert made not in listed and personal in listed
    # Nor can it be named elsewhere as theirs.
    r = await w.client.post("/api/v1/alert-rules", json={"name": "x", "agent_id": made, "metric": "error_rate",
                                                        "operator": ">", "threshold": 0.5, "window_minutes": 60})
    assert r.status_code in (404, 422)
    assert (await w.client.get(f"/api/v1/agents/{personal}")).status_code == 200


async def test_a_member_who_made_an_agent_keeps_it_and_the_owner_keeps_theirs(w):
    org = await w.org(0, [1])
    by_member = await w.agent(owner=1, org_id=org)
    by_owner = await w.agent(owner=0, org_id=org)
    w.as_user(1)
    assert (await w.client.get(f"/api/v1/agents/{by_member}")).status_code == 200  # made it, still in
    w.as_user(0)
    assert (await w.client.get(f"/api/v1/agents/{by_owner}")).status_code == 200
    assert (await w.client.get(f"/api/v1/agents/{by_member}")).status_code == 200  # the owner sees all


async def test_leaving_and_coming_back_gives_it_back(w):
    from app.models.org_member import OrgMember
    org = await w.org(0, [1])
    made = await w.agent(owner=1, org_id=org)
    await _leave(w, org, 1)
    w.as_user(1)
    assert (await w.client.get(f"/api/v1/agents/{made}")).status_code == 404
    async with w.factory() as db:
        db.add(OrgMember(org_id=org, user_id=w.users[1].id, role="member"))
        await db.commit()
    assert (await w.client.get(f"/api/v1/agents/{made}")).status_code == 200


async def test_the_accessible_agents_rule(w):
    """The SQL rule itself (core/agent_access.accessible_agents): personal, or
    an active organization's you have access to — a share, or owner/admin."""
    from sqlalchemy import select, update
    from app.core.agent_access import Access, accessible_agents
    from app.models.agent import Agent
    from app.models.organization import Organization
    org = await w.org(0, [1])
    personal, in_org = await w.agent(owner=1), await w.agent(owner=1, org_id=org)  # made: managed
    other_org = await w.org(2, [])
    elsewhere = await w.agent(owner=1, org_id=other_org)  # made in an organization they were never in

    async def mine(need: Access = Access.USE) -> set[str]:
        async with w.factory() as db:
            return set((await db.execute(select(Agent.id).where(accessible_agents(w.users[1].id, need)))).scalars())
    assert {personal, in_org} <= await mine(Access.MANAGE) and elsewhere not in await mine()
    async with w.factory() as db:  # the organization is closed
        await db.execute(update(Organization).where(Organization.id == org).values(is_active=False))
        await db.commit()
    assert in_org not in await mine() and personal in await mine()
