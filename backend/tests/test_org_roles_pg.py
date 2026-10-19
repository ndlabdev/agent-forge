"""Organization O1 (docs/ORG_PLAN.md §7.2–7.4): roles that mean something,
and how far an agent is shared — as a matrix of who × what, on real Postgres.
Skipped unless TEST_PG_URL is set."""

from __future__ import annotations

from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import select, update

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest.fixture(autouse=True)
def open_limits(w, monkeypatch):
    """The rate limiters need Redis; code that opens its own session uses the test database."""
    from app.core import database, rate_limit
    app = w.client._transport.app
    for name in dir(rate_limit):
        if name.endswith("_rate_limit"):
            app.dependency_overrides[getattr(rate_limit, name)] = lambda: None

    async def no_limit(*_a: Any, **_kw: Any) -> None:
        return None
    for module in ("app.api.v1.schedules", "app.api.v1.memories", "app.api.v1.examples"):
        mod = __import__(module, fromlist=["x"])
        if hasattr(mod, "check_rate_limit"):
            monkeypatch.setattr(mod, "check_rate_limit", no_limit)
    monkeypatch.setattr(database, "AsyncSessionFactory", w.factory)


# Who: 0 owner · 1 admin · 2 member (manage) · 3 member (automate) · 4 member (use) · 5 viewer (use) · 6 outsider
OWNER, ADMIN, MANAGER, AUTOMATOR, USER, VIEWER, OUTSIDER = range(7)


@pytest_asyncio.fixture()
async def team(w):
    """An organization with one of each, and its agent shared at each level."""
    from app.models.org_member import OrgMember
    from app.models.user import User
    async with w.factory() as db:
        extra = [User(email=f"x{i}@roles.test", name=f"u{i}", tier="pro", credits=500, is_active=True, is_verified=True)
                 for i in range(4)]
        db.add_all(extra)
        await db.commit()
    w.users.extend(extra)
    org = await w.org(OWNER, [ADMIN, MANAGER, AUTOMATOR, USER, VIEWER])
    async with w.factory() as db:
        for who, role in ((ADMIN, "admin"), (VIEWER, "viewer")):
            await db.execute(update(OrgMember).where(OrgMember.org_id == org, OrgMember.user_id == w.users[who].id)
                             .values(role=role))
        await db.commit()
    agent = await w.agent(owner=OWNER, org_id=org)
    w.as_user(OWNER)
    for who, level in ((MANAGER, "manage"), (AUTOMATOR, "automate"), (USER, "use"), (VIEWER, "use")):
        r = await w.client.post(f"/api/v1/orgs/agents/{agent}/assign", json={"user_id": w.users[who].id, "level": level})
        assert r.status_code == 201, r.text
    return org, agent


ALL = (OWNER, ADMIN, MANAGER, AUTOMATOR, USER, VIEWER, OUTSIDER)


async def _status(w: World, who: int, method: str, url: str, **kw: Any) -> int:
    w.as_user(who)
    return (await w.client.request(method, url, **kw)).status_code


def _expect(allowed: tuple[int, ...], yes: int, no_access: int = 404, too_low: int = 403) -> dict[int, int]:
    """What each person gets: *yes* if allowed; else 404 for the outsider (an
    agent's existence isn't told), 403 for someone in the organization."""
    return {who: yes if who in allowed else (no_access if who == OUTSIDER else too_low) for who in ALL}


# ── The matrix: who × what, on an organization's agent ───────


async def test_use_level_actions(w, team):
    _, agent = team
    users = (OWNER, ADMIN, MANAGER, AUTOMATOR, USER, VIEWER)
    got = {who: await _status(w, who, "GET", f"/api/v1/agents/{agent}") for who in ALL}
    assert got == _expect(users, 200)
    got = {who: await _status(w, who, "POST", f"/api/v1/agents/{agent}/chat/sessions", json={}) for who in ALL}
    assert got == _expect(users, 201)


async def test_automate_level_actions(w, team):
    _, agent = team
    automators = (OWNER, ADMIN, MANAGER, AUTOMATOR)
    got = {}
    for who in ALL:
        got[who] = await _status(w, who, "POST", f"/api/v1/agents/{agent}/schedules",
                                 json={"cron_expression": "0 9 * * *", "task_description": "daily"})
    assert got == _expect(automators, 201)


async def test_manage_level_actions(w, team):
    _, agent = team
    managers = (OWNER, ADMIN, MANAGER)
    got = {who: await _status(w, who, "PUT", f"/api/v1/agents/{agent}", json={"description": f"by {who}"}) for who in ALL}
    assert got == _expect(managers, 200)
    got = {who: await _status(w, who, "GET", f"/api/v1/agents/{agent}/examples") for who in ALL}
    assert got == _expect(managers, 200)
    got = {who: await _status(w, who, "POST", f"/api/v1/agents/{agent}/memories", json={"content": f"note {who}"})
           for who in ALL}
    assert got == _expect(managers, 201)
    # What the agent remembers about you: anyone who may use it.
    got = {who: await _status(w, who, "GET", f"/api/v1/agents/{agent}/memories/people") for who in ALL}
    assert got == _expect((OWNER, ADMIN, MANAGER, AUTOMATOR, USER, VIEWER), 200)


async def test_publishing_and_exporting_are_the_owners_and_admins(w, team):
    _, agent = team
    got = {who: await _status(w, who, "GET", f"/api/v1/agents/{agent}/export") for who in ALL}
    assert got == _expect((OWNER, ADMIN), 200)
    r_status = await _status(w, MANAGER, "PUT", f"/api/v1/agents/{agent}", json={"is_public": True})
    assert r_status == 403  # manages it, but handing its prompt outside is the owner's and admins' call
    assert await _status(w, ADMIN, "PUT", f"/api/v1/agents/{agent}", json={"is_public": True}) == 200


async def test_who_may_only_use_it_sees_what_it_does_not_how_it_is_made(w, team):
    _, agent = team
    for who, access, sees_prompt in ((OWNER, "manage", True), (MANAGER, "manage", True),
                                     (AUTOMATOR, "automate", False), (VIEWER, "use", False)):
        w.as_user(who)
        data = (await w.client.get(f"/api/v1/agents/{agent}")).json()["data"]
        assert data["access"] == access
        assert (data["system_prompt"] == "s") is sees_prompt, who
        assert data["name"] and "tools" in data


async def test_deleting_is_for_those_who_manage_it(w, team):
    _, agent = team
    assert await _status(w, AUTOMATOR, "DELETE", f"/api/v1/agents/{agent}") == 403
    assert await _status(w, MANAGER, "DELETE", f"/api/v1/agents/{agent}") == 204


async def test_a_403_says_what_it_takes(w, team):
    _, agent = team
    w.as_user(USER)
    r = await w.client.put(f"/api/v1/agents/{agent}", json={"description": "x"})
    detail = r.json()["detail"]
    assert (detail["code"], detail["need"], detail["have"]) == ("ACCESS_REQUIRED", "manage", "use")


async def test_analytics_show_everyone_only_to_those_who_manage(w, team):
    from app.models.run import Run
    _, agent = team
    async with w.factory() as db:
        db.add_all([Run(agent_id=agent, user_id=w.users[who].id, task="t", status="success") for who in (OWNER, USER, USER)])
        await db.commit()
    w.as_user(ADMIN)
    assert (await w.client.get(f"/api/v1/analytics/agents/{agent}")).json()["data"]["total_runs"] == 3
    w.as_user(USER)
    assert (await w.client.get(f"/api/v1/analytics/agents/{agent}")).json()["data"]["total_runs"] == 2
    w.as_user(AUTOMATOR)
    assert (await w.client.get(f"/api/v1/analytics/agents/{agent}")).json()["data"]["total_runs"] == 0


# ── Making agents ────────────────────────────────────────────


async def test_a_member_makes_an_organizations_agent_and_manages_it_a_viewer_cant(w, team):
    from app.models.agent_assignment import AgentAssignment
    org, _ = team
    w.as_user(USER)
    r = await w.client.post("/api/v1/agents", json={"name": "Mine", "system_prompt": "s", "org_agent": True})
    assert r.status_code == 201, r.text
    made = r.json()["data"]["id"]
    async with w.factory() as db:
        level = (await db.execute(select(AgentAssignment.level).where(
            AgentAssignment.agent_id == made, AgentAssignment.user_id == w.users[USER].id))).scalar_one()
    assert level == "manage"
    assert await _status(w, USER, "PUT", f"/api/v1/agents/{made}", json={"description": "mine"}) == 200
    # An admin can take it back: then it's theirs to use only if shared.
    w.as_user(ADMIN)
    assert (await w.client.delete(f"/api/v1/orgs/agents/{made}/assign/{w.users[USER].id}")).status_code == 204
    assert await _status(w, USER, "GET", f"/api/v1/agents/{made}") == 404
    w.as_user(VIEWER)
    r = await w.client.post("/api/v1/agents", json={"name": "V", "system_prompt": "s", "org_agent": True})
    assert (r.status_code, r.json()["detail"]["code"]) == (403, "ROLE_REQUIRED")
    assert org


async def test_a_member_cant_publish_a_new_organizations_agent(w, team):
    w.as_user(MANAGER)
    r = await w.client.post("/api/v1/agents", json={"name": "P", "system_prompt": "s", "org_agent": True, "is_public": True})
    assert r.status_code == 403


# ── Sharing ──────────────────────────────────────────────────


async def test_who_may_share_and_how_far(w, team):
    _, agent = team
    target = {"user_id": None}

    async def share(who: int, to: int, level: str) -> Any:
        w.as_user(who)
        target["user_id"] = w.users[to].id
        return await w.client.post(f"/api/v1/orgs/agents/{agent}/assign", json={"user_id": w.users[to].id, "level": level})
    assert (await share(MANAGER, USER, "automate")).status_code == 201  # who manages it shares it
    r = await share(AUTOMATOR, USER, "use")
    assert (r.status_code, r.json()["detail"]["need"]) == (403, "manage")
    r = await share(OWNER, VIEWER, "automate")
    assert (r.status_code, r.json()["detail"]["code"]) == (422, "VIEWER_USE_ONLY")
    r = await share(OWNER, ADMIN, "use")
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "ALREADY_MANAGES")
    w.as_user(MANAGER)
    rows = (await w.client.get(f"/api/v1/orgs/agents/{agent}/assignments")).json()["data"]
    levels = {r["user_id"]: r["level"] for r in rows}
    assert {levels[w.users[who].id] for who in (MANAGER, USER, VIEWER)} == {"manage", "automate", "use"}
    assert levels[w.users[USER].id] == "automate"
    assert (await w.client.get(f"/api/v1/orgs/agents/{agent}/assignments")).status_code == 200
    w.as_user(USER)
    assert (await w.client.get(f"/api/v1/orgs/agents/{agent}/assignments")).status_code == 403


async def test_only_an_organizations_own_agent_is_shared(w, team):
    org, _ = team
    personal = await w.agent(owner=OWNER)
    other_org = await w.org(6, [])
    elsewhere = await w.agent(owner=6, org_id=other_org)
    w.as_user(OWNER)
    r = await w.client.post(f"/api/v1/orgs/agents/{personal}/assign", json={"user_id": w.users[USER].id})
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "PERSONAL_AGENT")  # theirs, but only theirs
    r = await w.client.post(f"/api/v1/orgs/agents/{elsewhere}/assign", json={"user_id": w.users[USER].id})
    assert r.status_code == 404  # another organization's: not told it exists
    assert org


async def test_lowering_a_share_stops_what_ran_unattended(w, team):
    from app.models.agent_schedule import AgentSchedule
    _, agent = team
    w.as_user(AUTOMATOR)
    r = await w.client.post(f"/api/v1/agents/{agent}/schedules",
                            json={"cron_expression": "0 9 * * *", "task_description": "daily"})
    sid = r.json()["data"]["id"]
    hook = await w.enable(agent)
    w.as_user(OWNER)
    r = await w.client.post(f"/api/v1/orgs/agents/{agent}/assign", json={"user_id": w.users[AUTOMATOR].id, "level": "use"})
    assert r.status_code == 201
    async with w.factory() as db:
        schedule = await db.get(AgentSchedule, sid)
        from app.models.agent_webhook import AgentWebhook
        webhook = await db.get(AgentWebhook, hook["id"])
    assert (schedule.is_active, schedule.paused_reason) == (False, "access_lost")
    assert webhook.is_active is False


# ── Roles ────────────────────────────────────────────────────


async def test_inviting_is_for_owners_and_admins_below_themselves(w, team):
    async def invite(who: int, role: str) -> int:
        w.as_user(who)
        return (await w.client.post("/api/v1/orgs/invitations", json={"email": f"{role}{who}@example.com", "role": role})).status_code
    assert await invite(ADMIN, "member") == 201
    assert await invite(ADMIN, "viewer") == 201
    assert await invite(ADMIN, "admin") == 403
    assert await invite(OWNER, "admin") == 201
    assert await invite(MANAGER, "viewer") == 403
    from app.models.org_invitation import OrgInvitation
    async with w.factory() as db:
        roles = (await db.execute(select(OrgInvitation.role).where(
            OrgInvitation.org_id == team[0], OrgInvitation.email == "admin0@example.com"))).scalars().all()
    assert roles == ["admin"]


async def test_changing_roles_and_removing_only_below_you(w, team):
    async def change(who: int, target: int, role: str) -> int:
        w.as_user(who)
        return (await w.client.patch(f"/api/v1/orgs/members/{w.users[target].id}/role", json={"role": role})).status_code
    assert await change(ADMIN, USER, "admin") == 403  # not to your own level
    assert await change(ADMIN, OWNER, "member") == 403
    assert await change(MANAGER, USER, "viewer") == 403  # members don't manage people
    assert await change(OWNER, USER, "admin") == 200
    assert await change(ADMIN, USER, "member") == 403  # another admin now
    assert await change(OWNER, USER, "member") == 200
    w.as_user(ADMIN)
    assert (await w.client.delete(f"/api/v1/orgs/members/{w.users[OWNER].id}")).status_code == 403
    assert (await w.client.delete(f"/api/v1/orgs/members/{w.users[VIEWER].id}")).status_code == 204


async def test_becoming_a_viewer_stops_what_ran_unattended(w, team):
    from app.models.agent_schedule import AgentSchedule
    _, agent = team
    w.as_user(AUTOMATOR)
    sid = (await w.client.post(f"/api/v1/agents/{agent}/schedules",
                               json={"cron_expression": "0 9 * * *", "task_description": "d"})).json()["data"]["id"]
    w.as_user(OWNER)
    assert (await w.client.patch(f"/api/v1/orgs/members/{w.users[AUTOMATOR].id}/role", json={"role": "viewer"})).status_code == 200
    async with w.factory() as db:
        assert (await db.get(AgentSchedule, sid)).is_active is False
    w.as_user(AUTOMATOR)
    assert (await w.client.get(f"/api/v1/agents/{agent}")).json()["data"]["access"] == "use"  # capped


async def test_an_admin_who_becomes_a_member_keeps_managing_what_they_made(w, team):
    org, _ = team
    made = await w.agent(owner=ADMIN, org_id=org)
    w.as_user(OWNER)
    assert (await w.client.patch(f"/api/v1/orgs/members/{w.users[ADMIN].id}/role", json={"role": "member"})).status_code == 200
    w.as_user(ADMIN)
    assert (await w.client.get(f"/api/v1/agents/{made}")).json()["data"]["access"] == "manage"


async def test_everyone_sees_the_team_emails_only_owners_and_admins(w, team):
    w.as_user(USER)
    rows = (await w.client.get("/api/v1/orgs/members")).json()["data"]
    assert len(rows) == 6 and {r["role"] for r in rows} == {"owner", "admin", "member", "viewer"}
    assert [r["email"] for r in rows if r["email"]] == [w.users[USER].email]  # only their own
    w.as_user(ADMIN)
    rows = (await w.client.get("/api/v1/orgs/members")).json()["data"]
    assert all(r["email"] for r in rows)


async def test_the_roles_table_is_the_one_enforced(w, team):
    w.as_user(USER)
    data = (await w.client.get("/api/v1/orgs/roles")).json()["data"]
    assert [r["name"] for r in data["roles"]] == ["owner", "admin", "member", "viewer"]
    assert data["assignable"] == ["admin", "member", "viewer"]
    assert [lvl["name"] for lvl in data["levels"]] == ["use", "automate", "manage"]


async def test_the_database_keeps_roles_and_levels_valid(w, team):
    from sqlalchemy.exc import IntegrityError
    from app.models.org_member import OrgMember
    org, agent = team
    async with w.factory() as db:
        with pytest.raises(IntegrityError):
            await db.execute(update(OrgMember).where(OrgMember.org_id == org, OrgMember.user_id == w.users[USER].id)
                             .values(role="editor"))
    from app.models.agent_assignment import AgentAssignment
    async with w.factory() as db:
        with pytest.raises(IntegrityError):
            await db.execute(update(AgentAssignment).where(AgentAssignment.agent_id == agent).values(level="owner"))


# ── Unattended runs and approvals ────────────────────────────


async def test_running_unattended_needs_automate(w, team):
    from app.core.agent_access import can_run_unattended
    from app.models.agent import Agent
    _, agent_id = team
    async with w.factory() as db:
        agent = await db.get(Agent, agent_id)
        got = {who: await can_run_unattended(db, w.users[who].id, agent) for who in ALL}
    assert got == {OWNER: True, ADMIN: True, MANAGER: True, AUTOMATOR: True, USER: False, VIEWER: False, OUTSIDER: False}


async def test_a_users_approval_waits_for_the_agents_managers(w, team):
    from app.core.agent_access import approval_for_managers
    from app.models.agent import Agent
    from app.models.approval_request import ApprovalRequest
    from app.models.run import Run
    _, agent_id = team
    async with w.factory() as db:
        agent = await db.get(Agent, agent_id)
        assert await approval_for_managers(db, w.users[USER].id, agent) is True
        assert await approval_for_managers(db, w.users[MANAGER].id, agent) is False
        run = Run(agent_id=agent_id, user_id=w.users[USER].id, task="t", status="waiting_approval")
        db.add(run)
        await db.flush()
        approval = ApprovalRequest(run_id=run.id, user_id=w.users[USER].id, agent_id=agent_id, step=1,
                                   tool_name="email_send", tool_input={}, for_managers=True)
        db.add(approval)
        await db.commit()

    async def count(who: int) -> int:
        w.as_user(who)
        return (await w.client.get("/api/v1/approvals/count")).json()["data"]["count"]
    assert {who: await count(who) for who in (USER, MANAGER, ADMIN, AUTOMATOR)} == {USER: 0, MANAGER: 1, ADMIN: 1, AUTOMATOR: 0}
    w.as_user(USER)
    [mine] = (await w.client.get("/api/v1/approvals")).json()["data"]  # they see it waits
    assert (mine["for_managers"], mine["can_decide"]) == (True, False)
    r = await w.client.post(f"/api/v1/approvals/{approval.id}/decide", json={"action": "approve"})
    assert (r.status_code, r.json()["detail"]["code"]) == (403, "MANAGERS_DECIDE")
    w.as_user(AUTOMATOR)
    assert (await w.client.get(f"/api/v1/approvals/{approval.id}")).status_code == 404
    w.as_user(MANAGER)
    r = await w.client.post(f"/api/v1/approvals/{approval.id}/decide", json={"action": "approve"})
    assert r.status_code == 200, r.text
    async with w.factory() as db:
        assert (await db.get(ApprovalRequest, approval.id)).decided_by == w.users[MANAGER].id


async def test_managers_are_told_of_an_approval_they_decide(w, team, monkeypatch):
    from app.models.agent import Agent
    from app.models.notification import Notification
    from app.models.run import Run
    from app.workers import tasks
    pushed: list[str] = []

    async def push(_db: Any, *, user_id: str, **_kw: Any) -> None:
        pushed.append(user_id)
    monkeypatch.setattr(tasks, "_notify_approval_needed", push)
    _, agent_id = team
    async with w.factory() as db:
        agent = await db.get(Agent, agent_id)
        run = Run(agent_id=agent_id, user_id=w.users[USER].id, task="t", status="waiting_approval")
        db.add(run)
        await db.commit()
        await tasks._notify_managers(db, run, agent, approval_id="a1", tool_name="email_send")
        told = set((await db.execute(select(Notification.user_id).where(
            Notification.run_id == run.id, Notification.event == "approval_needed"))).scalars())
    managers = {w.users[who].id for who in (OWNER, ADMIN, MANAGER)}
    assert told == managers and set(pushed) == managers


# ── O2: the app is told what you may do, and why ─────────────


async def test_the_agent_says_your_access_and_where_it_comes_from(w, team):
    _, agent = team
    personal = await w.agent(owner=USER)

    async def detail(who: int, agent_id: str) -> dict:
        w.as_user(who)
        d = (await w.client.get(f"/api/v1/agents/{agent_id}")).json()["data"]
        return {k: d[k] for k in ("access", "access_via", "access_role", "shared_by")}
    assert await detail(OWNER, agent) == {"access": "manage", "access_via": "role", "access_role": "owner", "shared_by": None}
    assert await detail(ADMIN, agent) == {"access": "manage", "access_via": "role", "access_role": "admin", "shared_by": None}
    assert await detail(USER, agent) == {"access": "use", "access_via": "share", "access_role": "member", "shared_by": "u0"}
    assert await detail(USER, personal) == {"access": "manage", "access_via": "owner", "access_role": None, "shared_by": None}
    w.as_user(USER)
    assert (await w.client.get(f"/api/v1/agents/{agent}")).json()["data"]["shared_at"]


async def test_the_list_says_your_access_to_each_agent_in_a_fixed_number_of_queries(w, team):
    from sqlalchemy import event
    from app.core.agent_access import access_levels
    from app.models.agent import Agent
    org, agent = team
    extra = [await w.agent(owner=OWNER, org_id=org) for _ in range(5)]
    w.as_user(OWNER)
    for agent_id in extra[:3]:
        await w.client.post(f"/api/v1/orgs/agents/{agent_id}/assign", json={"user_id": w.users[USER].id, "level": "automate"})
    w.as_user(USER)
    items = {a["id"]: a["access"] for a in (await w.client.get("/api/v1/agents", params={"limit": 50})).json()["data"]}
    assert items[agent] == "use" and all(items[a] == "automate" for a in extra[:3])
    assert not set(extra[3:]) & set(items)  # not shared: not listed
    # However long the list, the same few queries.
    engine = w.factory.kw["bind"].sync_engine
    counted: list[str] = []

    def count(*_a: Any) -> None:
        counted.append("q")
    async with w.factory() as db:
        agents = list((await db.execute(select(Agent).where(Agent.org_id == org))).scalars())
        event.listen(engine, "before_cursor_execute", count)
        try:
            await access_levels(db, w.users[USER].id, agents)
        finally:
            event.remove(engine, "before_cursor_execute", count)
    assert len(agents) == 6 and len(counted) <= 2


async def test_people_are_told_when_their_access_changes_not_whoever_changed_it(w, team):
    from app.models.notification import Notification
    org, agent = team

    async def told(who: int) -> list[str]:
        async with w.factory() as db:
            return list((await db.execute(select(Notification.title).where(
                Notification.user_id == w.users[who].id, Notification.event == "access_changed")
                .order_by(Notification.created_at))).scalars())
    before = len(await told(USER))
    manager_before = len(await told(MANAGER))
    w.as_user(MANAGER)
    await w.client.post(f"/api/v1/orgs/agents/{agent}/assign", json={"user_id": w.users[USER].id, "level": "automate"})
    await w.client.delete(f"/api/v1/orgs/agents/{agent}/assign/{w.users[USER].id}")
    w.as_user(OWNER)
    await w.client.patch(f"/api/v1/orgs/members/{w.users[USER].id}/role", json={"role": "viewer"})
    await w.client.delete(f"/api/v1/orgs/members/{w.users[USER].id}")
    titles = (await told(USER))[before:]
    assert len(titles) == 4
    assert "access to" in titles[0] and "no longer shared" in titles[1]
    assert "role" in titles[2] and "viewer" in titles[2] and "removed" in titles[3]
    assert len(await told(MANAGER)) == manager_before  # who changed it isn't told
    # Lowering your own access: you did it, nobody tells you.
    w.as_user(MANAGER)
    r = await w.client.post(f"/api/v1/orgs/agents/{agent}/assign", json={"user_id": w.users[MANAGER].id, "level": "use"})
    assert r.status_code == 201
    assert len(await told(MANAGER)) == manager_before
    assert org


async def test_who_has_access_says_who_shared(w, team):
    _, agent = team
    w.as_user(MANAGER)
    rows = (await w.client.get(f"/api/v1/orgs/agents/{agent}/assignments")).json()["data"]
    assert {r["user_id"]: r["shared_by"] for r in rows}[w.users[USER].id] == "u0"


async def _select(w: World, who: int, org_id: str | None) -> None:
    """What *who* has selected in the app (it plays no part in what they may do)."""
    from app.models.user import User
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[who].id).values(active_org_id=org_id))
        await db.commit()
    w.users[who].active_org_id = org_id


async def test_sharing_goes_by_the_agents_organization_not_the_one_selected(w, team):
    org, agent = team
    other = await w.org(MANAGER, [])  # the manager's own organization, now selected
    await _select(w, MANAGER, other)
    await _select(w, OWNER, None)  # the owner: their personal space
    for who in (MANAGER, OWNER):
        w.as_user(who)
        r = await w.client.get(f"/api/v1/orgs/agents/{agent}/assignments")
        assert r.status_code == 200, r.text
        # The people to share with are the agent's organization's.
        assert len(r.json()["members"]) == 6
    w.as_user(MANAGER)
    r = await w.client.post(f"/api/v1/orgs/agents/{agent}/assign", json={"user_id": w.users[USER].id, "level": "automate"})
    assert r.status_code == 201, r.text
    assert (await w.client.delete(f"/api/v1/orgs/agents/{agent}/assign/{w.users[USER].id}")).status_code == 204
    # Someone of the selected organization isn't one of the agent's.
    r = await w.client.post(f"/api/v1/orgs/agents/{agent}/assign", json={"user_id": w.users[OUTSIDER].id, "level": "use"})
    assert r.status_code == 404
    assert org


async def test_who_has_access_shows_emails_only_to_owners_and_admins(w, team):
    _, agent = team
    w.as_user(MANAGER)  # manages the agent, a member of the organization
    body = (await w.client.get(f"/api/v1/orgs/agents/{agent}/assignments")).json()
    assert all(r["email"] is None for r in body["data"])
    assert [m["email"] for m in body["members"] if m["email"]] == [w.users[MANAGER].email]  # only their own
    w.as_user(ADMIN)
    body = (await w.client.get(f"/api/v1/orgs/agents/{agent}/assignments")).json()
    assert all(r["email"] for r in body["data"]) and all(m["email"] for m in body["members"])


async def test_who_shared_is_named_never_by_email(w, team):
    """The one who shared has no name: someone it is shared with doesn't get their email."""
    from app.models.user import User
    _, agent = team
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[OWNER].id).values(name=None))
        await db.commit()
    w.users[OWNER].name = None
    w.as_user(USER)
    d = (await w.client.get(f"/api/v1/agents/{agent}")).json()["data"]
    assert d["shared_by"] is None
    w.as_user(MANAGER)
    rows = (await w.client.get(f"/api/v1/orgs/agents/{agent}/assignments")).json()["data"]
    assert all(r["shared_by"] is None for r in rows)
    # Nor do the activity log (everyone in the organization reads it) or what people are told.
    w.as_user(OWNER)
    await w.client.post(f"/api/v1/orgs/agents/{agent}/assign", json={"user_id": w.users[USER].id, "level": "automate"})
    w.as_user(USER)
    email = w.users[OWNER].email.lower()
    log = (await w.client.get("/api/v1/org-activities")).text.lower()
    assert email not in log
    from app.models.notification import Notification
    async with w.factory() as db:
        told = (await db.execute(select(Notification.body).where(Notification.user_id == w.users[USER].id))).scalars().all()
    assert told and not any(email in b.lower() for b in told)


async def test_an_approval_says_whose_run_it_is(w, team):
    from app.models.approval_request import ApprovalRequest
    from app.models.run import Run
    _, agent = team
    async with w.factory() as db:
        run = Run(agent_id=agent, user_id=w.users[USER].id, task="t", status="waiting_approval")
        db.add(run)
        await db.flush()
        db.add(ApprovalRequest(run_id=run.id, agent_id=agent, user_id=w.users[USER].id, step=1, tool_name="x",
                               tool_input={}, for_managers=True))
        await db.commit()
    w.as_user(MANAGER)
    [a] = (await w.client.get("/api/v1/approvals")).json()["data"]
    assert (a["can_decide"], a["is_yours"], a["requested_by"]) == (True, False, w.users[USER].name)
    w.as_user(USER)
    [a] = (await w.client.get("/api/v1/approvals")).json()["data"]
    assert (a["can_decide"], a["is_yours"], a["requested_by"]) == (False, True, None)


async def test_the_tool_list_is_of_the_agents_organization_when_asked(w, team):
    from app.models.custom_tool import CustomTool
    org, _ = team
    async with w.factory() as db:
        db.add(CustomTool(user_id=w.users[OWNER].id, org_id=org, name="org_tool", display_name="Org tool",
                          description="d", url_template="https://example.com/x"))
        await db.commit()
    await _select(w, MANAGER, None)
    w.as_user(MANAGER)
    names = {t["name"] for t in (await w.client.get("/api/v1/tools")).json()["data"]}
    assert "org_tool" not in names  # their personal space is selected
    names = {t["name"] for t in (await w.client.get("/api/v1/tools", params={"org_id": org})).json()["data"]}
    assert "org_tool" in names
    w.as_user(OUTSIDER)
    assert (await w.client.get("/api/v1/tools", params={"org_id": org})).status_code == 404


async def test_an_optimization_holds_the_prompt_only_its_managers_read(w, team):
    """It carries the agent's prompt: once its maker no longer manages the agent
    (a share lowered, or they left), they don't read or discard it."""
    from app.models.agent_optimization import AgentOptimization
    org, agent = team
    async with w.factory() as db:
        opt = AgentOptimization(agent_id=agent, user_id=w.users[MANAGER].id, base_version=1,
                                base_prompt="The organization's prompt")
        db.add(opt)
        await db.commit()
        opt_id = opt.id
    url = f"/api/v1/agents/{agent}/optimizations/{opt_id}"
    assert await _status(w, MANAGER, "GET", url) == 200
    w.as_user(OWNER)
    r = await w.client.post(f"/api/v1/orgs/agents/{agent}/assign", json={"user_id": w.users[MANAGER].id, "level": "use"})
    assert r.status_code == 201
    w.as_user(MANAGER)
    r = await w.client.get(url)
    assert r.status_code == 403 and "organization's prompt" not in r.text
    assert await _status(w, MANAGER, "POST", f"{url}/discard") == 403
    assert org
