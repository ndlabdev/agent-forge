"""Agents — what the new screens stand on (docs/AGENTS_UI_PLAN.md AG1, §7), on
real Postgres: the 30-day trash (delete pauses schedules and keeps memory,
restore turns them back on from now, purge after 30 days or at once, who may),
sorting the list, an agent's overview, and duplicating one. Skipped unless
TEST_PG_URL."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, update

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest.fixture(autouse=True)
def no_rate_limits(w, monkeypatch):
    """No rate limiter (Redis), no widget cache (Redis)."""
    from app.api.v1 import agents as agents_api
    from app.core import rate_limit, widgets
    app = w.client._transport.app
    for name in dir(rate_limit):
        if name.endswith("_rate_limit"):
            app.dependency_overrides[getattr(rate_limit, name)] = lambda: None

    async def nothing(*_a, **_kw):
        return None
    monkeypatch.setattr(agents_api, "check_rate_limit", nothing)
    monkeypatch.setattr(widgets, "forget_agent_views", nothing)


async def _schedule(w: World, agent_id: str, owner: int = 0, *, active: bool = True, reason: str | None = None) -> str:
    from app.models.agent_schedule import AgentSchedule
    async with w.factory() as db:
        s = AgentSchedule(agent_id=agent_id, user_id=w.users[owner].id, cron_expression="0 9 * * *",
                          task_description="Daily digest", timezone="UTC", is_active=active,
                          paused_reason=reason, next_run_at=datetime.now(timezone.utc) + timedelta(hours=1)
                          if active else None)
        db.add(s)
        await db.commit()
        return s.id


async def _memory(w: World, agent_id: str) -> None:
    from app.models.agent_memory import AgentMemory
    async with w.factory() as db:
        db.add(AgentMemory(agent_id=agent_id, content="the customer prefers email", kind="note",
                           pinned=False, source="user"))
        await db.commit()


async def _count(w: World, model, *where) -> int:
    async with w.factory() as db:
        return (await db.execute(select(func.count()).select_from(model).where(*where))).scalar_one()


async def _agent_row(w: World, agent_id: str):
    from app.models.agent import Agent
    async with w.factory() as db:
        return await db.get(Agent, agent_id)


# ── The trash ────────────────────────────────────────────────


async def test_deleting_pauses_its_schedules_keeps_its_memory_and_lists_it_as_restorable(w):
    from app.models.agent_memory import AgentMemory
    from app.models.agent_schedule import AgentSchedule
    aid = await w.agent(0)
    on = await _schedule(w, aid)
    off = await _schedule(w, aid, active=False, reason="failures")
    await _memory(w, aid)
    w.as_user(0)
    assert (await w.client.delete(f"/api/v1/agents/{aid}")).status_code == 204
    async with w.factory() as db:
        s_on, s_off = await db.get(AgentSchedule, on), await db.get(AgentSchedule, off)
        assert (s_on.is_active, s_on.paused_reason, s_on.next_run_at) == (False, "agent_deleted", None)
        assert s_off.paused_reason == "failures"  # paused before: left alone
    assert await _count(w, AgentMemory, AgentMemory.agent_id == aid) == 1
    row = await _agent_row(w, aid)
    assert (row.is_active, row.deleted_by, row.purged_at) == (False, w.users[0].id, None)
    trash = (await w.client.get("/api/v1/agents/deleted")).json()["data"]
    item = next(t for t in trash if t["id"] == aid)
    assert (item["deleted_by"], item["schedules_paused"]) == ("you", 1)
    until = datetime.fromisoformat(item["restorable_until"])
    assert abs((until - datetime.now(timezone.utc)) - timedelta(days=30)) < timedelta(minutes=1)
    # its page says it was deleted, and until when it can come back
    r = await w.client.get(f"/api/v1/agents/{aid}")
    assert r.status_code == 410 and r.json()["detail"]["code"] == "AGENT_DELETED"
    assert r.json()["detail"]["deleted_by"] == "you"


async def test_restoring_brings_it_back_and_turns_its_schedules_on_from_now(w):
    from app.models.agent_schedule import AgentSchedule
    aid = await w.agent(0)
    on = await _schedule(w, aid)
    off = await _schedule(w, aid, active=False, reason="failures")
    w.as_user(0)
    await w.client.delete(f"/api/v1/agents/{aid}")
    # deleted two days ago: its 09:00 runs since then are missed, not caught up
    async with w.factory() as db:
        from app.models.agent import Agent
        await db.execute(update(Agent).where(Agent.id == aid).values(
            deleted_at=datetime.now(timezone.utc) - timedelta(days=2)))
        await db.commit()
    r = await w.client.post(f"/api/v1/agents/{aid}/restore")
    assert r.status_code == 200, r.text
    assert r.json()["data"]["restored"] == {"schedules_resumed": 1, "prompt_missing": False}
    async with w.factory() as db:
        s_on, s_off = await db.get(AgentSchedule, on), await db.get(AgentSchedule, off)
        assert (s_on.is_active, s_on.paused_reason) == (True, None)
        assert s_on.next_run_at > datetime.now(timezone.utc)
        assert (s_off.is_active, s_off.paused_reason) == (False, "failures")
    row = await _agent_row(w, aid)
    assert (row.is_active, row.deleted_at, row.deleted_by) == (True, None, None)
    assert (await w.client.get(f"/api/v1/agents/{aid}")).status_code == 200
    assert all(t["id"] != aid for t in (await w.client.get("/api/v1/agents/deleted")).json()["data"])
    # restoring twice: it's not in the trash any more
    assert (await w.client.post(f"/api/v1/agents/{aid}/restore")).status_code == 404


async def test_after_30_days_its_memory_is_purged_and_it_cant_come_back(w):
    from app.core import agent_trash
    from app.models.agent import Agent
    from app.models.agent_memory import AgentMemory
    old, recent = await w.agent(0), await w.agent(0)
    for aid in (old, recent):
        await _memory(w, aid)
    w.as_user(0)
    for aid in (old, recent):
        await w.client.delete(f"/api/v1/agents/{aid}")
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == old).values(
            deleted_at=datetime.now(timezone.utc) - timedelta(days=30, minutes=1)))
        await db.commit()
    async with w.factory() as db:
        assert await agent_trash.purge_expired(db) >= 1
        await db.commit()
    assert await _count(w, AgentMemory, AgentMemory.agent_id == old) == 0
    assert await _count(w, AgentMemory, AgentMemory.agent_id == recent) == 1
    assert (await _agent_row(w, old)).purged_at is not None
    trash = [t["id"] for t in (await w.client.get("/api/v1/agents/deleted")).json()["data"]]
    assert old not in trash and recent in trash
    assert (await w.client.post(f"/api/v1/agents/{old}/restore")).status_code == 404
    assert (await w.client.get(f"/api/v1/agents/{old}")).status_code == 404
    # the row stays: its runs keep pointing at it
    assert await _count(w, Agent, Agent.id == old) == 1


async def test_delete_now_or_from_the_trash_removes_its_memory_at_once(w):
    from app.models.agent_memory import AgentMemory
    now, later = await w.agent(0), await w.agent(0)
    for aid in (now, later):
        await _memory(w, aid)
    w.as_user(0)
    assert (await w.client.delete(f"/api/v1/agents/{now}", params={"now": "true"})).status_code == 204
    assert await _count(w, AgentMemory, AgentMemory.agent_id == now) == 0
    assert (await w.client.post(f"/api/v1/agents/{now}/restore")).status_code == 404
    await w.client.delete(f"/api/v1/agents/{later}")
    assert (await w.client.post(f"/api/v1/agents/{later}/purge")).status_code == 204
    assert await _count(w, AgentMemory, AgentMemory.agent_id == later) == 0
    assert (await w.client.post(f"/api/v1/agents/{later}/restore")).status_code == 404
    assert (await w.client.post(f"/api/v1/agents/{later}/purge")).status_code == 404


async def test_an_agent_deleted_before_the_trash_isnt_offered(w):
    from app.models.agent import Agent
    aid = await w.agent(0)
    async with w.factory() as db:  # deleted the old way: no deleted_at
        await db.execute(update(Agent).where(Agent.id == aid).values(is_active=False))
        await db.commit()
    w.as_user(0)
    assert all(t["id"] != aid for t in (await w.client.get("/api/v1/agents/deleted")).json()["data"])
    assert (await w.client.post(f"/api/v1/agents/{aid}/restore")).status_code == 404
    assert (await w.client.get(f"/api/v1/agents/{aid}")).status_code == 404


async def test_who_may_restore_is_who_would_manage_it(w):
    org = await w.org(0, [1, 2])
    theirs = await w.agent(1, org)  # member 1 made it: they manage it (a share); owner 0 by role
    used = await w.agent(0, org)
    await w.assign(org, used, 2)    # member 2 may only use it
    mine = await w.agent(2)          # member 2's own personal agent
    w.as_user(1)
    assert (await w.client.delete(f"/api/v1/agents/{theirs}")).status_code == 204
    w.as_user(0)
    assert (await w.client.delete(f"/api/v1/agents/{used}")).status_code == 204
    w.as_user(2)
    assert (await w.client.delete(f"/api/v1/agents/{mine}")).status_code == 204
    # the organization's owner sees both of its agents, deleted by whom
    w.as_user(0)
    trash = {t["id"]: t for t in (await w.client.get("/api/v1/agents/deleted")).json()["data"]}
    assert set(trash) >= {theirs, used} and mine not in trash
    assert trash[theirs]["deleted_by"] == w.users[1].name
    # one who may only use it neither sees it nor restores it, nor its page;
    # nor another member's they weren't given — but their own personal one, yes
    w.as_user(2)
    trash2 = [t["id"] for t in (await w.client.get("/api/v1/agents/deleted")).json()["data"]]
    assert used not in trash2 and theirs not in trash2 and mine in trash2
    assert (await w.client.post(f"/api/v1/agents/{used}/restore")).status_code == 404
    assert (await w.client.get(f"/api/v1/agents/{used}")).status_code == 404
    assert (await w.client.post(f"/api/v1/agents/{theirs}/restore")).status_code == 404
    # the owner restores the member's
    w.as_user(0)
    assert (await w.client.post(f"/api/v1/agents/{theirs}/restore")).status_code == 200


async def test_a_restore_and_the_purge_cant_both_win(w):
    from app.core import agent_trash
    from app.models.agent import Agent
    aid = await w.agent(0)
    w.as_user(0)
    await w.client.delete(f"/api/v1/agents/{aid}")
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == aid).values(
            deleted_at=datetime.now(timezone.utc) - timedelta(days=31)))
        await db.commit()
    async with w.factory() as db:
        assert await agent_trash.restore_agent(db, aid) is None  # past 30 days: not restorable
    async with w.factory() as db:
        assert await agent_trash.purge_expired(db) >= 1
        await db.commit()
        assert await agent_trash.purge_expired(db) == 0 or (await db.get(Agent, aid)).purged_at is not None
    async with w.factory() as db:
        assert await agent_trash.restore_agent(db, aid) is None


async def test_an_admin_turning_on_a_deleted_agent_restores_it_or_refuses_if_gone_for_good(w):
    from app.models.admin_audit_log import AdminAuditLog
    from app.models.agent import Agent
    from app.models.agent_schedule import AgentSchedule
    trashed, gone, moderated, back = (await w.agent(0), await w.agent(0), await w.agent(0), await w.agent(0))
    sid = await _schedule(w, trashed)
    w.as_user(0)
    for aid in (trashed, gone):
        await w.client.delete(f"/api/v1/agents/{aid}")
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == gone).values(
            deleted_at=datetime.now(timezone.utc) - timedelta(days=31)))
        # turned back on by an admin before this: on, though deleted_at stayed
        await db.execute(update(Agent).where(Agent.id == back).values(deleted_at=datetime.now(timezone.utc)))
        await db.commit()
    w.users[2].is_admin = True
    w.as_user(2)
    try:
        listed = {a["id"]: a["deleted"] for a in (await w.client.get(
            "/api/v1/admin/agents", params={"search": "", "limit": 100})).json()["data"]}
        assert listed.get(trashed) == "in_trash" and listed.get(gone) == "for_good" and listed.get(back) is None
        # an admin's own deactivation isn't an owner's delete
        assert (await w.client.patch(f"/api/v1/admin/agents/{moderated}", json={"is_active": False})).status_code == 200
        assert (await w.client.get(f"/api/v1/admin/agents/{moderated}")).json()["data"]["deleted"] is None
        assert (await w.client.get(f"/api/v1/admin/agents/{trashed}")).json()["data"]["deleted"] == "in_trash"
        # in the trash → the owner's restore: out of the trash, its schedule back on
        assert (await w.client.patch(f"/api/v1/admin/agents/{trashed}", json={"is_active": True})).status_code == 200
        async with w.factory() as db:
            audit = (await db.execute(select(AdminAuditLog.changes).where(
                AdminAuditLog.target_id == trashed))).scalar_one()
        assert json.loads(audit)["is_active"] == {"from": False, "to": True, "restored": True, "schedules_resumed": 1}
        row = await _agent_row(w, trashed)
        assert row.is_active and row.deleted_at is None and row.deleted_by is None
        async with w.factory() as db:
            s = await db.get(AgentSchedule, sid)
            assert s.is_active and s.paused_reason is None and s.next_run_at is not None
        # deleted for good → no
        r = await w.client.patch(f"/api/v1/admin/agents/{gone}", json={"is_active": True})
        assert r.status_code == 409 and r.json()["detail"]["code"] == "AGENT_DELETED_FOR_GOOD"
        assert not (await _agent_row(w, gone)).is_active
    finally:
        w.users[2].is_admin = False
    w.as_user(0)
    assert trashed not in [t["id"] for t in (await w.client.get("/api/v1/agents/deleted")).json()["data"]]
    assert (await w.client.get(f"/api/v1/agents/{trashed}")).status_code == 200


# ── Sorting the list ─────────────────────────────────────────


async def _named(w: World, owner: int, name: str, *, runs: int = 0, last_run: datetime | None = None,
                 created: datetime | None = None) -> str:
    from app.models.agent import Agent
    aid = await w.agent(owner)
    values = {"name": name, "total_runs": runs, "last_run_at": last_run}
    if created:
        values["created_at"] = created
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == aid).values(**values))
        await db.commit()
    return aid


async def _all(w: World, sort: str, limit: int = 2) -> list[str]:
    names, cursor = [], None
    while True:
        params = {"sort": sort, "limit": limit, "space": "personal", **({"cursor": cursor} if cursor else {})}
        r = await w.client.get("/api/v1/agents", params=params)
        assert r.status_code == 200, r.text
        body = r.json()
        names += [a["name"] for a in body["data"]]
        cursor = body["meta"]["next_cursor"]
        if not cursor:
            return names


async def test_the_list_sorts_by_recent_use_newest_name_or_runs_across_pages(w):
    now = datetime.now(timezone.utc)
    await _named(w, 0, "beta", runs=5, last_run=now - timedelta(hours=1), created=now - timedelta(days=9))
    await _named(w, 0, "Alpha", runs=1, created=now - timedelta(days=1))           # never run: by creation
    await _named(w, 0, "delta", runs=9, last_run=now - timedelta(days=3), created=now - timedelta(days=5))
    await _named(w, 0, "Charlie", runs=0, created=now - timedelta(days=7))
    await _named(w, 0, "echo", runs=2, last_run=now - timedelta(minutes=5), created=now - timedelta(days=20))
    w.as_user(0)
    assert await _all(w, "recent") == ["echo", "beta", "Alpha", "delta", "Charlie"]
    assert await _all(w, "newest") == ["Alpha", "delta", "Charlie", "beta", "echo"]
    assert await _all(w, "name") == ["Alpha", "beta", "Charlie", "delta", "echo"]
    assert await _all(w, "runs") == ["delta", "beta", "echo", "Alpha", "Charlie"]
    assert (await w.client.get("/api/v1/agents", params={"sort": "nope"})).status_code == 422
    assert (await w.client.get("/api/v1/agents", params={"sort": "name", "cursor": "garbage"})).status_code == 400


async def test_a_card_says_when_it_last_ran_and_how_many_runs_failed_this_week(w):
    from app.models.run import Run
    aid = await w.agent(0)
    async with w.factory() as db:
        now = datetime.now(timezone.utc)
        for status, age, extra in (("error", 1, {}), ("timeout", 2, {}), ("error", 9, {}), ("success", 1, {}),
                                   ("error", 1, {"origin": "eval"})):
            db.add(Run(agent_id=aid, user_id=w.users[0].id, task="t", status=status,
                       created_at=now - timedelta(days=age), **extra))
        await db.commit()
    w.as_user(0)
    d = next(a for a in (await w.client.get("/api/v1/agents")).json()["data"] if a["id"] == aid)
    assert d["recent_failed"] == 2  # this week's, not the eval's, not last week's


async def test_a_finished_run_marks_when_the_agent_last_ran(w):
    from app.workers.tasks.run_finish import _update_agent_stats
    aid = await w.agent(0)
    async with w.factory() as db:
        await _update_agent_stats(db, aid, True)
        await db.commit()
    row = await _agent_row(w, aid)
    assert row.last_run_at is not None and row.total_runs == 1


# ── Overview ─────────────────────────────────────────────────


async def test_the_overview_says_what_it_has_and_how_it_does(w):
    from app.models.agent_knowledge_base import AgentKnowledgeBase
    from app.models.knowledge_base import KnowledgeBase
    from app.models.run import Run
    aid = await w.agent(0)
    await _schedule(w, aid)
    await _schedule(w, aid, active=False, reason="failures")
    async with w.factory() as db:
        kb = KnowledgeBase(user_id=w.users[0].id, name="Help")
        db.add(kb)
        await db.flush()
        db.add(AgentKnowledgeBase(agent_id=aid, kb_id=kb.id))
        now = datetime.now(timezone.utc)
        db.add(Run(agent_id=aid, user_id=w.users[0].id, task="t", status="success", created_at=now))
        db.add(Run(agent_id=aid, user_id=w.users[0].id, task="t", status="error", error_message="quota",
                   created_at=now))
        await db.commit()
    w.as_user(0)
    d = (await w.client.get(f"/api/v1/agents/{aid}/overview")).json()["data"]
    assert d["schedules"] == {"active": 1, "paused": 1}
    assert (d["knowledge_bases"], d["webhooks"], d["widget_on"], d["published"]) == (1, 0, False, False)
    assert d["runs_7d"] == {"total": 2, "failed": 1}
    assert d["recent_errors"][0]["message"] == "quota"
    # managers only
    org = await w.org(0, [1])
    shared = await w.agent(0, org)
    await w.assign(org, shared, 1)
    w.as_user(1)
    assert (await w.client.get(f"/api/v1/agents/{shared}/overview")).status_code == 403


# ── Duplicate ────────────────────────────────────────────────


async def test_duplicating_copies_its_settings_and_knowledge_not_its_history(w):
    from app.models.agent import Agent
    from app.models.agent_knowledge_base import AgentKnowledgeBase
    from app.models.agent_memory import AgentMemory
    from app.models.agent_schedule import AgentSchedule
    from app.models.knowledge_base import KnowledgeBase
    aid = await w.agent(0)
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == aid).values(
            name="Support", description="d", system_prompt="be kind", tools=["web_search"], max_steps=7,
            output_schema={"type": "object"}, approval_config={"enabled": True, "tools": ["web_search"]},
            interop={"mcp": True}, memory_notes=True))
        kb = KnowledgeBase(user_id=w.users[0].id, name="Help")
        db.add(kb)
        await db.flush()
        db.add(AgentKnowledgeBase(agent_id=aid, kb_id=kb.id))
        await db.commit()
    await _schedule(w, aid)
    await _memory(w, aid)
    w.as_user(0)
    r = await w.client.post(f"/api/v1/agents/{aid}/duplicate")
    assert r.status_code == 201, r.text
    cid = r.json()["data"]["id"]
    copy = await _agent_row(w, cid)
    assert (copy.name, copy.description, copy.system_prompt, copy.tools, copy.max_steps) == (
        "Support (copy)", "d", "be kind", ["web_search"], 7)
    assert copy.output_schema == {"type": "object"} and copy.approval_config["tools"] == ["web_search"]
    assert copy.memory_notes is True and copy.interop is None and copy.total_runs == 0
    assert await _count(w, AgentKnowledgeBase, AgentKnowledgeBase.agent_id == cid) == 1
    assert await _count(w, AgentSchedule, AgentSchedule.agent_id == cid) == 0
    assert await _count(w, AgentMemory, AgentMemory.agent_id == cid) == 0


async def test_a_member_duplicating_an_organizations_agent_manages_the_copy(w):
    from app.models.agent_assignment import AgentAssignment
    org = await w.org(0, [1, 2])
    theirs = await w.agent(1, org)
    used = await w.agent(0, org)
    await w.assign(org, used, 2)
    w.as_user(1)
    r = await w.client.post(f"/api/v1/agents/{theirs}/duplicate")
    assert r.status_code == 201
    cid = r.json()["data"]["id"]
    assert (await _agent_row(w, cid)).org_id == org
    async with w.factory() as db:
        level = (await db.execute(select(AgentAssignment.level).where(
            AgentAssignment.agent_id == cid, AgentAssignment.user_id == w.users[1].id))).scalar_one()
    assert level == "manage"
    # one who may only use it can't copy how it's made
    w.as_user(2)
    assert (await w.client.post(f"/api/v1/agents/{used}/duplicate")).status_code == 403
