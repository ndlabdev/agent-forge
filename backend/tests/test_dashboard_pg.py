"""GET /dashboard/summary (docs/DASHBOARD_PLAN.md §7), on real Postgres: runs
counted as the Runs page counts them, the selected space (yours, or an
organization — everyone's for its owner and admins), credits spent by the
ledger's rule, what needs you everywhere, what runs now and next, and the
first steps. Skipped unless TEST_PG_URL."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import update

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]

NOW = lambda: datetime.now(timezone.utc)  # noqa: E731


async def _add(w: World, *rows) -> list:
    async with w.factory() as db:
        db.add_all(rows)
        await db.flush()
        ids = [r.id for r in rows]
        await db.commit()
    return ids


def _run(w: World, aid: str, who: int = 0, **kw):
    from app.models.run import Run
    return Run(agent_id=aid, user_id=w.users[who].id, task=kw.pop("task", "t"), status=kw.pop("status", "success"), **kw)


async def _summary(w: World, period: int = 7) -> dict:
    r = await w.client.get("/api/v1/dashboard/summary", params={"period": period})
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _kind(s: dict, kind: str) -> dict | None:
    return next((i for i in s["attention"] if i["kind"] == kind), None)


async def _personal(w: World, i: int) -> None:
    from app.models.user import User
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[i].id).values(active_org_id=None))
        await db.commit()
    w.users[i].active_org_id = None


async def _role(w: World, org: str, i: int, role: str) -> None:
    from app.models.org_member import OrgMember
    async with w.factory() as db:
        await db.execute(update(OrgMember).where(OrgMember.org_id == org, OrgMember.user_id == w.users[i].id)
                         .values(role=role))
        await db.commit()


# ── Numbers ──────────────────────────────────────────────────


async def test_runs_are_counted_as_the_runs_page_counts_them(w):
    aid = await w.agent(0)
    (parent,) = await _add(w, _run(w, aid))
    await _add(w, _run(w, aid, status="error"), _run(w, aid, status="timeout"), _run(w, aid, status="running"),
               _run(w, aid, status="cancelled"), _run(w, aid, origin="eval"), _run(w, aid, parent_run_id=parent),
               _run(w, aid, created_at=NOW() - timedelta(days=10)),
               _run(w, aid, created_at=NOW() - timedelta(days=20)))     # before the period before
    w.as_user(0)
    n = (await _summary(w))["numbers"]
    # 1 + error + timeout + running + cancelled; not the eval, the step, nor 10 days ago
    assert (n["runs"], n["succeeded"], n["failed"]) == (5, 1, 2)
    assert n["success_rate"] == round(1 / 3, 4)          # of the finished ones
    assert len(n["daily"]) == 7 and n["daily"][-1]["other"] == 2
    assert n["previous"] == {"runs": 1, "failed": 0}      # 10 days ago: the 7 days before
    assert (await _summary(w, 30))["numbers"]["runs"] == 7
    r = await w.client.get("/api/v1/dashboard/summary", params={"period": 14})
    assert r.status_code == 422


async def test_no_finished_run_no_rate(w):
    w.as_user(0)
    n = (await _summary(w))["numbers"]
    assert n["runs"] == 0 and n["success_rate"] is None


# ── The space ────────────────────────────────────────────────


async def test_personal_shows_your_own_agents_runs_an_organization_its_own(w):
    org = await w.org(0, [1])
    mine, theirs = await w.agent(0), await w.agent(0, org_id=org)
    await _add(w, _run(w, mine), _run(w, theirs), _run(w, theirs, who=1))
    w.as_user(0)                     # the owner, in the organization
    s = await _summary(w)
    assert s["space"] == {"org_id": org, "name": "o", "everyone": True}
    assert s["numbers"]["runs"] == 2 and {r["agent_id"] for r in s["recent_runs"]} == {theirs}
    w.as_user(1)                     # a member: their own
    s = await _summary(w)
    assert (s["space"]["everyone"], s["numbers"]["runs"]) == (False, 1)
    await _personal(w, 0)
    w.as_user(0)
    s = await _summary(w)
    assert s["space"]["org_id"] is None
    assert s["numbers"]["runs"] == 1 and [r["agent_id"] for r in s["recent_runs"]] == [mine]


async def test_an_admin_sees_everyone_s_like_the_owner_but_only_the_owner_buys_credits(w):
    org = await w.org(0, [1, 2], credits=5)
    await _spent(w, org)
    await _role(w, org, 2, "admin")
    aid = await w.agent(0, org_id=org)
    await _add(w, _run(w, aid, who=1), _run(w, aid, who=0))
    w.as_user(2)
    s = await _summary(w)
    assert s["space"]["everyone"] and s["numbers"]["runs"] == 2
    # billing: require_org_owner — an admin can't top it up, so isn't told it's low
    assert s["credits"]["can_top_up"] is False and _kind(s, "low_credits") is None
    w.as_user(0)
    s = await _summary(w)
    assert s["credits"]["can_top_up"] is True and _kind(s, "low_credits")["examples"][0]["id"] == org


async def test_credits_are_the_space_s_wallet_and_spending_by_the_ledger_rule(w):
    from app.models.credit_transaction import CreditTransaction as T
    org = await w.org(0, [1], credits=40, tier="business")
    u0, u1 = w.users[0].id, w.users[1].id

    def tx(user, type_, amount, org_id=None, days=0):
        return T(user_id=user, org_id=org_id, type=type_, amount=amount, balance_after=0,
                 created_at=NOW() - timedelta(days=days))
    await _add(w,
               tx(u0, "deduction", -5),                       # personal: spent 5
               tx(u0, "reservation", -3),                     # held for a run still going: spent until returned
               tx(u0, "refund", -3),                          # a failed run's hold, turned into a refund: nothing
               tx(u0, "refund", 1),                           # an image cheaper than held: 1 back
               tx(u0, "purchase", 100),                       # not spending
               tx(u0, "deduction", -50, days=9),              # the period before
               tx(u0, "deduction", -100, days=20),            # before that: neither
               tx(u0, "deduction", -7, org), tx(u1, "deduction", -11, org))
    w.as_user(0)
    c = (await _summary(w))["credits"]
    assert (c["balance"], c["tier"], c["monthly"], c["used"], c["used_by"], c["can_top_up"]) == \
        (40, "business", 4000, 18, "everyone", True)
    w.as_user(1)
    c = (await _summary(w))["credits"]
    assert (c["used"], c["used_by"], c["can_top_up"]) == (11, "you", False)
    await _personal(w, 0)
    w.as_user(0)
    c = (await _summary(w))["credits"]
    # 5 + 3 held - 1 given back; the failed run's returned hold isn't spending
    assert (c["balance"], c["monthly"], c["used"], c["previous_used"]) == (500, 1200, 7, 50)
    assert (await _summary(w, 30))["credits"]["used"] == 157


# ── Needs your attention ─────────────────────────────────────


async def test_failed_runs_are_yours_of_the_last_day_by_agent(w):
    a, b = await w.agent(0), await w.agent(0)
    await _add(w, _run(w, a, status="error"), _run(w, a, status="timeout"), _run(w, b, status="error"),
               _run(w, a, status="error", created_at=NOW() - timedelta(hours=25)),
               _run(w, a, status="error", origin="eval"), _run(w, a, status="cancelled"))
    w.as_user(0)
    item = _kind(await _summary(w), "failed_runs")
    assert (item["count"], item["agents"]) == (3, 2)
    assert [(e["id"], e["count"]) for e in item["examples"]] == [(a, 2), (b, 1)]
    w.as_user(1)
    assert _kind(await _summary(w), "failed_runs") is None


async def test_approvals_waiting_for_you(w):
    from app.models.approval_request import ApprovalRequest
    aid = await w.agent(0)
    (rid,) = await _add(w, _run(w, aid, status="waiting_approval"))
    await _add(w, ApprovalRequest(run_id=rid, user_id=w.users[0].id, agent_id=aid, step=1, tool_name="t", tool_input={}),
               ApprovalRequest(run_id=rid, user_id=w.users[0].id, agent_id=aid, step=2, tool_name="t", tool_input={},
                               status="approved"))
    w.as_user(0)
    s = await _summary(w)
    assert _kind(s, "approvals")["count"] == 1
    assert s["running"]["waiting"] == 1
    w.as_user(1)
    assert _kind(await _summary(w), "approvals") is None


async def test_paused_schedules_by_failures_or_lost_access_not_by_you_or_the_trash(w):
    from app.models.agent_schedule import AgentSchedule
    a, gone = await w.agent(0), await w.agent(0)

    def sched(aid, reason, active=False):
        return AgentSchedule(agent_id=aid, user_id=w.users[0].id, cron_expression="0 9 * * *", task_description="Digest",
                             timezone="UTC", is_active=active, paused_reason=reason)
    await _add(w, sched(a, "failures"), sched(a, "access_lost"), sched(a, None), sched(gone, "agent_deleted"))
    from app.models.agent import Agent
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == gone).values(is_active=False, deleted_at=NOW()))
        await db.commit()
    w.as_user(0)
    item = _kind(await _summary(w), "paused_schedules")
    assert item["count"] == 2 and {e["reason"] for e in item["examples"]} == {"failures", "access_lost"}


async def test_kb_documents_failed_or_stuck_in_knowledge_bases_you_manage(w):
    from app.models.kb_document import KBDocument
    from app.models.knowledge_base import KnowledgeBase
    org = await w.org(0, [1])
    mine_kb, org_kb = KnowledgeBase(user_id=w.users[0].id, name="Mine"), KnowledgeBase(
        user_id=w.users[1].id, org_id=org, name="Shared")
    await _add(w, mine_kb, org_kb)

    def doc(kb, status, minutes=0):
        return KBDocument(kb_id=kb.id, user_id=w.users[0].id, filename="f.pdf", content_type="application/pdf",
                          size_bytes=1, storage_path=f"x/{uuid.uuid4().hex}", status=status,
                          status_at=NOW() - timedelta(minutes=minutes))
    await _add(w, doc(mine_kb, "error"), doc(mine_kb, "processing", minutes=40), doc(mine_kb, "processing", minutes=5),
               doc(mine_kb, "ready"), doc(org_kb, "error"))
    w.as_user(0)                     # owner: manages the organization's KB too
    item = _kind(await _summary(w), "kb_documents")
    assert item["count"] == 3
    assert {(e["name"], e["count"], e["space"]) for e in item["examples"]} == {("Mine", 2, None), ("Shared", 1, "o")}
    w.as_user(1)                     # a member doesn't manage it (and has none of their own)
    assert _kind(await _summary(w), "kb_documents") is None


async def test_mcp_servers_broken_or_signed_out_open_alerts_and_webhook_callbacks(w):
    from app.models.agent_webhook import AgentWebhook
    from app.models.alert_rule import AlertIncident, AlertRule
    from app.models.mcp_server import McpServer
    aid = await w.agent(0)
    u0 = w.users[0].id
    await _add(w, McpServer(user_id=u0, name="Docs", url="https://a.test", needs_sign_in=True),
               McpServer(user_id=u0, name="Search", url="https://b.test", last_error="boom"),
               McpServer(user_id=u0, name="Fine", url="https://c.test"),
               McpServer(user_id=u0, name="Old", url="https://d.test", last_error="x", is_active=False),
               AgentWebhook(agent_id=aid, user_id=u0, trigger_token_hash=uuid.uuid4().hex,
                            callback_paused_reason="It answered 500 three times"))
    (rule,) = await _add(w, AlertRule(user_id=u0, agent_id=aid, name="r", metric="error_rate", operator="gt",
                                      threshold=20, window_minutes=60, cooldown_minutes=60))
    await _add(w, AlertIncident(rule_id=rule, user_id=u0, agent_id=aid, value=50, peak=50),
               AlertIncident(rule_id=rule, user_id=u0, agent_id=None, value=40, peak=60,
                             started_at=NOW() - timedelta(hours=30), ended_at=NOW() - timedelta(hours=29)))
    w.as_user(0)
    s = await _summary(w)
    mcp = _kind(s, "mcp_servers")
    assert mcp["count"] == 2 and {(e["name"], e["reason"]) for e in mcp["examples"]} == {
        ("Docs", "needs_sign_in"), ("Search", "error")}
    agent_name = (await w.client.get(f"/api/v1/agents/{aid}")).json()["data"]["name"]
    assert [e["name"] for e in _kind(s, "alerts_open")["examples"]] == [
        f"{agent_name}: 50% of runs failed in the last hour"]
    assert [e["id"] for e in _kind(s, "webhook_callbacks")["examples"]] == [aid]
    w.as_user(1)
    s = await _summary(w)
    assert not {"mcp_servers", "alerts_open", "webhook_callbacks"} & {i["kind"] for i in s["attention"]}


async def _spent(w: World, org: str, who: int = 0, days: int = 1) -> None:
    from app.models.credit_transaction import CreditTransaction as T
    await _add(w, T(user_id=w.users[who].id, org_id=org, type="deduction", amount=-1, balance_after=0,
                    created_at=NOW() - timedelta(days=days)))


async def test_low_credits_yours_by_your_threshold_and_organizations_you_top_up(w):
    from app.models.usage_alert import UsageAlert
    from app.models.user import User
    org = await w.org(0, [1], credits=5)
    w.as_user(0)
    # a new organization that hasn't spent anything yet isn't news
    assert _kind(await _summary(w), "low_credits") is None
    await _spent(w, org, days=40)
    assert _kind(await _summary(w), "low_credits") is None
    await _spent(w, org)
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[1].id).values(credits=15))
        await db.commit()
    w.users[1].credits = 15
    w.as_user(0)                     # 500 of their own; the organization has 5 and they top it up
    item = _kind(await _summary(w), "low_credits")
    # its name says where it is: no space label beside it
    assert [(e["id"], e["name"], e["count"], e["space"]) for e in item["examples"]] == [(org, "o", 5, None)]
    w.as_user(1)                     # a member: only their own, 15 < 20
    item = _kind(await _summary(w), "low_credits")
    assert [(e["id"], e["count"]) for e in item["examples"]] == [(None, 15)] and item["threshold"] == 20
    await _add(w, UsageAlert(user_id=w.users[1].id, low_credit_threshold=10))
    assert _kind(await _summary(w), "low_credits") is None


# ── Now and next ─────────────────────────────────────────────


async def test_running_now_and_coming_up_in_the_space(w):
    from app.models.agent_schedule import AgentSchedule
    a = await w.agent(0)
    await _add(w, _run(w, a, status="running"), _run(w, a, status="pending"), _run(w, a, status="success"),
               _run(w, a, status="running", origin="eval"))

    def sched(hours, active=True, who=0):
        return AgentSchedule(agent_id=a, user_id=w.users[who].id, cron_expression="0 9 * * *", task_description=f"in {hours}h",
                             timezone="UTC", is_active=active, next_run_at=NOW() + timedelta(hours=hours))
    await _add(w, sched(30), sched(5), sched(1), sched(2, active=False))
    w.as_user(0)
    s = await _summary(w)
    assert (s["running"]["working"], s["running"]["waiting"], len(s["running"]["runs"])) == (2, 0, 2)
    assert [u["task"] for u in s["upcoming"]] == ["in 1h", "in 5h"]
    w.as_user(1)
    s = await _summary(w)
    assert s["running"]["working"] == 0 and s["upcoming"] == []


# ── First steps ──────────────────────────────────────────────


async def test_getting_started_ticks_itself_off(w):
    from app.models.agent_schedule import AgentSchedule
    from app.models.knowledge_base import KnowledgeBase
    w.as_user(1)
    assert (await _summary(w))["getting_started"] == {"agent": False, "run": False, "knowledge": False,
                                                       "automation": False}
    aid = await w.agent(1)
    await _add(w, _run(w, aid, who=1))
    assert (await _summary(w))["getting_started"] == {"agent": True, "run": True, "knowledge": False,
                                                       "automation": False}
    await _add(w, KnowledgeBase(user_id=w.users[1].id, name="k"),
               AgentSchedule(agent_id=aid, user_id=w.users[1].id, cron_expression="0 9 * * *",
                             task_description="d", timezone="UTC"))
    assert all((await _summary(w))["getting_started"].values())


async def test_in_an_organization_a_member_sees_their_own_schedules_its_owner_all(w):
    from app.models.agent_schedule import AgentSchedule
    org = await w.org(0, [1])
    aid = await w.agent(0, org_id=org)
    await w.assign(org, aid, 1)
    await _add(w, *[AgentSchedule(agent_id=aid, user_id=w.users[who].id, cron_expression="0 9 * * *",
                                  task_description=f"of u{who}", timezone="UTC",
                                  next_run_at=NOW() + timedelta(hours=1 + who)) for who in (0, 1)])
    w.as_user(0)
    assert [u["task"] for u in (await _summary(w))["upcoming"]] == ["of u0", "of u1"]
    w.as_user(1)
    assert [u["task"] for u in (await _summary(w))["upcoming"]] == ["of u1"]

