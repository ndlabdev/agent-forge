"""The Dashboard, in one call (docs/DASHBOARD_PLAN.md §7).

What needs you — across every space, each line saying where — and, for the
space selected in the app (your own, or an organization: users.active_org_id,
only what the app shows — core/org_scope): what is running, what runs next,
how the period went, what it cost, and your latest runs.

Runs are counted as the Runs page and an agent's Overview count them: not
eval runs, not runs made by another run (a step). In an organization its
owner and admins see everyone's runs and credits, anyone else their own — the
rule of an agent's Monitoring tab and the organization's spending page.

No server cache: someone who approves a tool call and comes back must not
still see it waiting. Every query is bounded.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import Date as SADate, and_, cast, exists, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent_access import Access, accessible_agents
from app.core.org_scope import MANAGERS
from app.models.agent import Agent
from app.models.organization import Organization
from app.models.org_member import OrgMember
from app.models.run import Run, RunStatus
from app.models.user import User

EXAMPLES = 3            # names shown under an attention line
LIST = 5                # running now, coming up, recent runs
FAILED = (RunStatus.ERROR, RunStatus.TIMEOUT)
LOW_CREDITS_DEFAULT = 20


@dataclass(frozen=True)
class Space:
    """What the app shows: your own things (org_id None), or an organization's
    — all of it for its owner and admins (*everyone*), else your share."""
    user_id: str
    org_id: str | None
    org_name: str | None
    everyone: bool
    # Only an organization's owner buys its credits (billing: require_org_owner).
    owner: bool = False


def window(days: int) -> tuple[datetime, datetime]:
    """The period — *days* whole UTC days, today included — and the start of
    the one before it, of the same length. Runs and credits both use it."""
    since = (datetime.now(timezone.utc) - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return since, since - timedelta(days=days)


def _own_runs():
    """Runs as the Runs page lists them by default."""
    return [Run.parent_run_id.is_(None), Run.origin.is_distinct_from("eval")]


def _space_runs(space: Space) -> list:
    """Runs of the space's agents — a join on Agent is the caller's."""
    if space.org_id is None:
        return [Run.user_id == space.user_id, Agent.org_id.is_(None)]
    where = [Agent.org_id == space.org_id]
    if not space.everyone:
        where.append(Run.user_id == space.user_id)
    return where


def _managed_orgs(user_id: str):
    return select(OrgMember.org_id).join(Organization, Organization.id == OrgMember.org_id).where(
        OrgMember.user_id == user_id, OrgMember.role.in_(MANAGERS), Organization.is_active.is_(True))


def _manages(model, user_id: str):
    """Rows of *model* the person manages: their own personal ones, and an
    organization's where they are its owner or an admin (core/org_scope)."""
    return or_(and_(model.org_id.is_(None), model.user_id == user_id), model.org_id.in_(_managed_orgs(user_id)))


async def space_of(db: AsyncSession, user: User) -> Space:
    from app.api.deps import get_active_org
    active = await get_active_org(user, db)
    if active is None:
        return Space(user.id, None, None, True, True)
    member, org = active
    return Space(user.id, org.id, org.name, member.role in MANAGERS, member.role == "owner")


async def _org_names(db: AsyncSession, ids: set[str | None]) -> dict[str, str]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return dict((await db.execute(select(Organization.id, Organization.name).where(Organization.id.in_(ids)))).all())


# ── Needs your attention ─────────────────────────────────────


async def attention(db: AsyncSession, user: User) -> list[dict]:
    """What is waiting on you, everywhere. Only the kinds with something in
    them; each with up to EXAMPLES named examples (and the space of each)."""
    from app.api.v1.approvals import _decidable
    from app.models.agent_schedule import AgentSchedule
    from app.models.agent_webhook import AgentWebhook
    from app.core.alerts import headline
    from app.models.alert_rule import AlertIncident, AlertRule
    from app.models.approval_request import ApprovalRequest, ApprovalStatus
    from app.models.kb_document import KBDocument, KBDocumentStatus
    from app.models.knowledge_base import KnowledgeBase
    from app.models.mcp_server import McpServer
    from app.models.usage_alert import UsageAlert

    uid = user.id
    now = datetime.now(timezone.utc)
    day_ago = now - timedelta(hours=24)
    items: list[dict] = []
    spaces: list[tuple[dict, str | None]] = []   # (example, org_id) to name after

    def add(kind: str, count: int, examples: list[tuple[dict, str | None]], **extra) -> None:
        if count:
            items.append({"kind": kind, "count": count, "examples": [e for e, _ in examples], **extra})
            spaces.extend(examples)

    # Tool calls waiting for your decision.
    approvals = (await db.execute(select(func.count()).select_from(ApprovalRequest).where(
        _decidable(uid), ApprovalRequest.status == ApprovalStatus.PENDING))).scalar_one()
    add("approvals", approvals, [])

    # Your runs that failed in the last 24 hours, by agent.
    failed = (await db.execute(
        select(Agent.id, Agent.name, Agent.org_id, func.count().label("n"))
        .select_from(Run).join(Agent, Agent.id == Run.agent_id)
        .where(Run.user_id == uid, *_own_runs(), Run.status.in_(FAILED), Run.created_at >= day_ago)
        .group_by(Agent.id, Agent.name, Agent.org_id).order_by(func.count().desc(), Agent.name).limit(50))).all()
    add("failed_runs", sum(r.n for r in failed),
        [({"id": r.id, "name": r.name, "count": r.n}, r.org_id) for r in failed[:EXAMPLES]],
        agents=len(failed))

    # Your schedules stopped by failures or lost access (not those of an
    # agent in the trash — restoring it turns them back on).
    paused_where = [AgentSchedule.user_id == uid, AgentSchedule.is_active.is_(False),
                    AgentSchedule.paused_reason.in_(("failures", "access_lost")), Agent.is_active.is_(True)]
    paused_n = (await db.execute(select(func.count()).select_from(AgentSchedule)
                                 .join(Agent, Agent.id == AgentSchedule.agent_id).where(*paused_where))).scalar_one()
    paused = (await db.execute(
        select(AgentSchedule.id, AgentSchedule.task_description, AgentSchedule.paused_reason, Agent.id.label("agent_id"),
               Agent.name, Agent.org_id).join(Agent, Agent.id == AgentSchedule.agent_id).where(*paused_where)
        .order_by(AgentSchedule.updated_at.desc()).limit(EXAMPLES))).all()
    add("paused_schedules", paused_n, [({"id": r.agent_id, "name": r.name, "detail": r.task_description[:80],
                                         "reason": r.paused_reason}, r.org_id) for r in paused])

    # Documents that couldn't be read, or are stuck, in knowledge bases you manage.
    stale = now - timedelta(seconds=KBDocumentStatus.STALE_AFTER_SECONDS)
    bad_doc = or_(KBDocument.status == KBDocumentStatus.ERROR,
                  and_(KBDocument.status.in_(KBDocumentStatus.ACTIVE),
                       or_(KBDocument.status_at.is_(None), KBDocument.status_at < stale)))
    kbs = (await db.execute(
        select(KnowledgeBase.id, KnowledgeBase.name, KnowledgeBase.org_id, func.count().label("n"))
        .select_from(KBDocument).join(KnowledgeBase, KnowledgeBase.id == KBDocument.kb_id)
        .where(KnowledgeBase.is_active.is_(True), _manages(KnowledgeBase, uid), bad_doc)
        .group_by(KnowledgeBase.id, KnowledgeBase.name, KnowledgeBase.org_id)
        .order_by(func.count().desc()).limit(50))).all()
    add("kb_documents", sum(r.n for r in kbs), [({"id": r.id, "name": r.name, "count": r.n}, r.org_id)
                                                for r in kbs[:EXAMPLES]])

    # MCP servers you manage that stopped working, or need signing in again.
    mcp_where = [McpServer.is_active.is_(True), _manages(McpServer, uid),
                 or_(McpServer.needs_sign_in.is_(True), McpServer.last_error.is_not(None))]
    mcp_n = (await db.execute(select(func.count()).select_from(McpServer).where(*mcp_where))).scalar_one()
    mcp = (await db.execute(select(McpServer.id, McpServer.name, McpServer.org_id, McpServer.needs_sign_in)
                            .where(*mcp_where).order_by(McpServer.name).limit(EXAMPLES))).all()
    add("mcp_servers", mcp_n, [({"id": r.id, "name": r.name, "reason": "needs_sign_in" if r.needs_sign_in else "error"},
                                r.org_id) for r in mcp])

    # Your alert rules' incidents still open (docs/ALERTS_PLAN.md A2).
    open_where = [AlertIncident.user_id == uid, AlertIncident.ended_at.is_(None)]
    open_n = (await db.execute(select(func.count()).select_from(AlertIncident).where(*open_where))).scalar_one()
    open_incs = (await db.execute(
        select(AlertIncident, AlertRule, Agent.name).join(AlertRule, AlertRule.id == AlertIncident.rule_id)
        .outerjoin(Agent, Agent.id == AlertIncident.agent_id).where(*open_where)
        .order_by(AlertIncident.started_at.desc()).limit(EXAMPLES))).all()
    add("alerts_open", open_n, [({"id": i.id, "name": headline(r, n or "An agent", i.value)[:140], "at": i.started_at},
                                 i.org_id) for i, r, n in open_incs])

    # Callbacks a webhook stopped sending, on agents you manage.
    hooks_where = [AgentWebhook.is_active.is_(True), AgentWebhook.callback_paused_reason.is_not(None),
                   Agent.is_active.is_(True), accessible_agents(uid, Access.MANAGE)]
    hooks_n = (await db.execute(select(func.count()).select_from(AgentWebhook)
                                .join(Agent, Agent.id == AgentWebhook.agent_id).where(*hooks_where))).scalar_one()
    hooks = (await db.execute(select(Agent.id, Agent.name, Agent.org_id).select_from(AgentWebhook)
                              .join(Agent, Agent.id == AgentWebhook.agent_id)
                              .where(*hooks_where).order_by(Agent.name).limit(EXAMPLES))).all()
    add("webhook_callbacks", hooks_n, [({"id": r.id, "name": r.name}, r.org_id) for r in hooks])

    # Credits running low: yours, and those of organizations you own — only
    # their owner can buy them credits.
    threshold = (await db.execute(select(UsageAlert.low_credit_threshold)
                                  .where(UsageAlert.user_id == uid))).scalar_one_or_none()
    threshold = LOW_CREDITS_DEFAULT if threshold is None else threshold
    low: list[tuple[dict, str | None]] = []
    if user.credits < threshold:
        low.append(({"id": None, "name": "Your credits", "count": user.credits}, None))
    # An organization only once it spends: a new one at 0 credits isn't news.
    from app.core.org_usage import counts as spends
    from app.models.credit_transaction import CreditTransaction as T
    in_use = exists().where(T.org_id == Organization.id, spends, T.created_at >= now - timedelta(days=30))
    for oid, name, credits in (await db.execute(
            select(Organization.id, Organization.name, Organization.credits)
            .where(Organization.owner_id == uid, Organization.is_active.is_(True), Organization.credits < threshold,
                   in_use)
            .order_by(Organization.name).limit(EXAMPLES))).all():
        # Its name says where it is: no space label beside it.
        low.append(({"id": oid, "name": name, "count": credits}, None))
    add("low_credits", len(low), low, threshold=threshold)

    names = await _org_names(db, {oid for _, oid in spaces})
    for example, oid in spaces:
        example["space"] = names.get(oid) if oid else None
    return items


# ── The selected space ───────────────────────────────────────


async def credits(db: AsyncSession, user: User, space: Space, days: int) -> dict:
    """The wallet of the space: what is left, what the plan adds a month, and
    what was spent in the period (the rule of core/org_usage: a run's credits
    given back don't count as spent)."""
    from app.api.v1.billing import PLAN_CONFIG
    from app.core.org_usage import counts, spent
    from app.models.credit_transaction import CreditTransaction as T
    since, before = window(days)
    if space.org_id is None:
        balance, tier = user.credits, user.tier
        where = [T.user_id == user.id, T.org_id.is_(None)]
    else:
        balance, tier = (await db.execute(select(Organization.credits, Organization.tier)
                                          .where(Organization.id == space.org_id))).one()
        where = [T.org_id == space.org_id]
        if not space.everyone:
            where.append(T.user_id == user.id)
    used, previous = (await db.execute(select(
        func.coalesce(func.sum(spent).filter(T.created_at >= since), 0),
        func.coalesce(func.sum(spent).filter(T.created_at < since), 0))
        .where(*where, T.created_at >= before, counts))).one()
    return {
        "balance": balance,
        "tier": tier,
        "monthly": PLAN_CONFIG.get(tier, {}).get("monthly_credits", 0),
        "used": int(used or 0),
        # The period before, as long: to compare with.
        "previous_used": int(previous or 0),
        # Spending of everyone in it, or only yours (a member of an organization).
        "used_by": "everyone" if space.everyone else "you",
        "can_top_up": space.owner,
    }


async def numbers(db: AsyncSession, space: Space, days: int) -> dict:
    """Runs in the period: how many, how many succeeded / failed, by day."""
    since, before = window(days)
    ok = Run.status == RunStatus.SUCCESS
    bad = Run.status.in_(FAILED)
    rows = (await db.execute(
        select(cast(func.date_trunc("day", Run.created_at), SADate).label("day"), func.count().label("n"),
               func.count().filter(ok).label("ok"), func.count().filter(bad).label("bad"))
        .select_from(Run).join(Agent, Agent.id == Run.agent_id)
        .where(*_space_runs(space), *_own_runs(), Run.created_at >= since)
        .group_by(text("1")).order_by(text("1")))).all()
    by_day = {str(r.day): r for r in rows}
    today = datetime.now(timezone.utc).date()
    daily = []
    for i in range(days):
        d = str(today - timedelta(days=days - 1 - i))
        r = by_day.get(d)
        daily.append({"date": d, "succeeded": r.ok if r else 0, "failed": r.bad if r else 0,
                      "other": (r.n - r.ok - r.bad) if r else 0})
    succeeded = sum(d["succeeded"] for d in daily)
    failed = sum(d["failed"] for d in daily)
    prev = (await db.execute(
        select(func.count().label("n"), func.count().filter(bad).label("bad"))
        .select_from(Run).join(Agent, Agent.id == Run.agent_id)
        .where(*_space_runs(space), *_own_runs(), Run.created_at >= before, Run.created_at < since))).one()
    return {
        "runs": sum(d["succeeded"] + d["failed"] + d["other"] for d in daily),
        "succeeded": succeeded,
        "failed": failed,
        # Of the finished runs; None when none finished.
        "success_rate": round(succeeded / (succeeded + failed), 4) if succeeded + failed else None,
        "daily": daily,
        # The period before, as long: to compare with.
        "previous": {"runs": prev.n, "failed": prev.bad},
    }


async def running(db: AsyncSession, space: Space) -> dict:
    """Runs not finished yet: working (or queued), and waiting for a person."""
    from app.api.v1.runs import _source_of_run
    where = [*_space_runs(space), *_own_runs(), Run.status.in_(RunStatus.ACTIVE)]
    counts = dict((await db.execute(select(Run.status, func.count()).join(Agent, Agent.id == Run.agent_id)
                                    .where(*where).group_by(Run.status))).all())
    rows = (await db.execute(
        select(Run.id, Run.agent_id, Agent.name, Run.task, Run.status, Run.created_at, _source_of_run().label("source"))
        .join(Agent, Agent.id == Run.agent_id).where(*where)
        .order_by(Run.created_at.desc()).limit(LIST))).all()
    return {
        "working": counts.get(RunStatus.PENDING, 0) + counts.get(RunStatus.RUNNING, 0),
        "waiting": counts.get(RunStatus.WAITING_APPROVAL, 0),
        "runs": [{"id": r.id, "agent_id": r.agent_id, "agent_name": r.name, "task": (r.task or "")[:160],
                  "status": r.status, "created_at": r.created_at, "source": r.source} for r in rows],
    }


async def upcoming(db: AsyncSession, space: Space, hours: int = 24) -> list[dict]:
    """The space's schedules that run next, within *hours*."""
    from app.models.agent_schedule import AgentSchedule
    now = datetime.now(timezone.utc)
    where = [AgentSchedule.is_active.is_(True), AgentSchedule.next_run_at.is_not(None),
             AgentSchedule.next_run_at <= now + timedelta(hours=hours), Agent.is_active.is_(True)]
    if space.org_id is None:
        where += [AgentSchedule.user_id == space.user_id, Agent.org_id.is_(None)]
    else:
        where.append(Agent.org_id == space.org_id)
        if not space.everyone:
            where.append(AgentSchedule.user_id == space.user_id)
    rows = (await db.execute(
        select(AgentSchedule.id, AgentSchedule.agent_id, Agent.name, AgentSchedule.task_description,
               AgentSchedule.next_run_at).join(Agent, Agent.id == AgentSchedule.agent_id)
        .where(*where).order_by(AgentSchedule.next_run_at).limit(LIST))).all()
    return [{"id": r.id, "agent_id": r.agent_id, "agent_name": r.name, "task": (r.task_description or "")[:160],
             "next_run_at": r.next_run_at} for r in rows]


async def recent_runs(db: AsyncSession, space: Space) -> list[dict]:
    from app.api.v1.runs import _source_of_run
    rows = (await db.execute(
        select(Run.id, Run.agent_id, Agent.name, Run.task, Run.status, Run.created_at, Run.duration_ms,
               _source_of_run().label("source"))
        .join(Agent, Agent.id == Run.agent_id).where(*_space_runs(space), *_own_runs())
        .order_by(Run.created_at.desc()).limit(LIST))).all()
    return [{"id": r.id, "agent_id": r.agent_id, "agent_name": r.name, "task": (r.task or "")[:300],
             "status": r.status, "created_at": r.created_at, "duration_ms": r.duration_ms, "source": r.source}
            for r in rows]


async def getting_started(db: AsyncSession, user: User) -> dict:
    """The first steps, done or not — from what exists, anywhere you work."""
    from app.models.agent_schedule import AgentSchedule
    from app.models.agent_webhook import AgentWebhook
    from app.models.agent_widget import AgentWidget
    from app.models.knowledge_base import KnowledgeBase
    from app.core import org_scope
    uid = user.id
    usable = and_(Agent.is_active.is_(True), accessible_agents(uid, Access.USE))
    member_orgs = select(OrgMember.org_id).where(OrgMember.user_id == uid)
    has = lambda q: db.execute(select(exists(q)))  # noqa: E731
    agent = (await has(select(Agent.id).where(usable))).scalar()
    ran = (await has(select(Run.id).where(Run.user_id == uid, Run.origin.is_distinct_from("eval")))).scalar()
    knowledge = (await has(select(KnowledgeBase.id).where(
        KnowledgeBase.is_active.is_(True),
        or_(org_scope.visible(KnowledgeBase, uid, None), KnowledgeBase.org_id.in_(member_orgs))))).scalar()
    mine = select(Agent.id).where(usable)
    automated = (await has(select(AgentSchedule.id).where(AgentSchedule.user_id == uid))).scalar() \
        or (await has(select(AgentWebhook.id).where(AgentWebhook.is_active.is_(True),
                                                    AgentWebhook.agent_id.in_(mine)))).scalar() \
        or (await has(select(AgentWidget.id).where(AgentWidget.is_active.is_(True),
                                                   AgentWidget.agent_id.in_(mine)))).scalar()
    return {"agent": bool(agent), "run": bool(ran), "knowledge": bool(knowledge), "automation": bool(automated)}


async def summary(db: AsyncSession, user: User, days: int) -> dict:
    space = await space_of(db, user)
    return {
        "space": {"org_id": space.org_id, "name": space.org_name, "everyone": space.everyone},
        "period_days": days,
        "attention": await attention(db, user),
        "running": await running(db, space),
        "upcoming": await upcoming(db, space),
        "numbers": await numbers(db, space, days),
        "credits": await credits(db, user, space, days),
        "recent_runs": await recent_runs(db, space),
        "getting_started": await getting_started(db, user),
    }
