"""The Activity page (docs/ACTIVITY_PLAN.md): the changes made in the space
selected in the app, and its runs as one line a day.

What a space shows: in your own space, the changes you made there (``org_id``
NULL, by you); in an organization, the changes its members made in it — all
of them for its owner and admins; for anyone else, all but **Keys & access**
(who added a secret, made an API key, or let a tool run without asking: Q3).

Runs aren't lines (Q2): each day says how many runs there were and how many
failed, counted as the Dashboard counts them (core/dashboard), by the day of
the viewer's time zone — so a day's line and the Runs page it opens agree.
"""

from __future__ import annotations

import zoneinfo
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import and_, case, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.dashboard import FAILED, Space, _own_runs, _space_runs
from app.models.activity import Activity
from app.models.agent import Agent
from app.models.run import Run, RunStatus
from app.models.user import User

PERIODS = (7, 30, 90)
MAX_DAYS = 366
PAGE = 100
MAX_PAGE = 200

# Changes that let something act with less asking, or hold a key: in an
# organization, only its owner and admins see them (Q3).
ACCESS_EVENTS = ("mcp.tool_unattended", "custom_tool.unattended")
ACCESS_PREFIXES = ("secret", "api_key", "provider_key")
# The filter chips, by the first part of an event's type. Older lines
# ("workflow.*", "knowledge_base.*") keep showing where they belong; runs
# ("run.*", recorded before runs became a line a day) don't show.
KINDS: dict[str, tuple[str, ...]] = {
    "agents": ("agent", "eval", "prompt", "workflow"),
    "knowledge": ("kb", "knowledge_base"),
    "tools": ("custom_tool", "mcp"),
    "automations": ("schedule", "webhook", "widget"),
    "access": ACCESS_PREFIXES,
    "team": ("member", "org", "invitation"),
}


def kind_of(event_type: str) -> str | None:
    """The chip a line belongs to (None: not shown)."""
    if event_type in ACCESS_EVENTS:
        return "access"
    prefix = event_type.split(".", 1)[0]
    return next((k for k, prefixes in KINDS.items() if prefix in prefixes), None)


def _kind_sql():
    prefix = func.split_part(Activity.event_type, ".", 1)
    return case(
        (Activity.event_type.in_(ACCESS_EVENTS), literal("access")),
        *[(prefix.in_(prefixes), literal(kind)) for kind, prefixes in KINDS.items()],
        else_=literal(None),
    )


@dataclass(frozen=True)
class Window:
    """Whole days of the viewer's time zone: [since, until)."""
    tz: str
    first: date
    last: date
    since: datetime
    until: datetime

    @property
    def days(self) -> int:
        return (self.last - self.first).days + 1


def time_zone(name: str | None) -> zoneinfo.ZoneInfo:
    """The viewer's time zone; ValueError if it isn't one."""
    try:
        return zoneinfo.ZoneInfo(name or "UTC")
    except (zoneinfo.ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("Unknown time zone") from exc


def window_of(period: int | None, start: date | None, end: date | None, tz_name: str | None,
              now: datetime | None = None) -> Window:
    """*period* days ending today, or *start* to *end* (both included) — in
    the viewer's time zone. ValueError when it isn't one we take."""
    tz = time_zone(tz_name)
    today = (now or datetime.now(tz)).astimezone(tz).date()
    if start or end:
        if not (start and end) or start > end:
            raise ValueError("A range needs a start on or before its end")
        if (end - start).days + 1 > MAX_DAYS:
            raise ValueError(f"A range is at most {MAX_DAYS} days")
        first, last = start, end
    else:
        days = period or 7
        if days not in PERIODS:
            raise ValueError(f"The period is one of {', '.join(map(str, PERIODS))} days")
        first, last = today - timedelta(days=days - 1), today

    def midnight(d: date) -> datetime:
        return datetime(d.year, d.month, d.day, tzinfo=tz)
    return Window(tz.key, first, last, midnight(first), midnight(last + timedelta(days=1)))


def sees_access(space: Space) -> bool:
    return space.org_id is None or space.everyone


def _in_space(space: Space):
    if space.org_id is None:
        return and_(Activity.org_id.is_(None), Activity.actor_id == space.user_id)
    return Activity.org_id == space.org_id


async def lines(db: AsyncSession, space: Space, w: Window, *, kind: str | None = None,
                agent_id: str | None = None, actor_id: str | None = None,
                cursor: tuple[datetime, str] | None = None, limit: int = PAGE) -> tuple[list[dict], tuple | None]:
    """The space's changes in *w*, newest first: up to *limit*, and where the
    next page starts (or None)."""
    kind_sql = _kind_sql()
    actor = aliased(User, name="actor")
    where = [_in_space(space), Activity.created_at >= w.since, Activity.created_at < w.until,
             kind_sql.is_not(None)]
    if not sees_access(space):
        where.append(kind_sql != "access")
    if kind:
        where.append(kind_sql == kind)
    if agent_id:
        where.append(Activity.agent_id == agent_id)
    if actor_id:
        where.append(Activity.actor_id == actor_id)
    if cursor:
        at, last_id = cursor
        where.append(or_(Activity.created_at < at, and_(Activity.created_at == at, Activity.id < last_id)))
    rows = (await db.execute(
        select(Activity, kind_sql.label("kind"), actor.name, actor.avatar_url)
        .join(actor, actor.id == Activity.actor_id)
        .where(*where)
        .order_by(Activity.created_at.desc(), Activity.id.desc())
        .limit(limit + 1)
    )).all()
    more = len(rows) > limit
    rows = rows[:limit]
    out = [{
        "id": a.id, "event_type": a.event_type, "kind": k,
        "actor_id": a.actor_id, "actor_name": name, "actor_avatar": avatar,
        "target_type": a.target_type, "target_id": a.target_id, "target_name": a.target_name,
        "agent_id": a.agent_id, "summary": a.summary, "metadata": a.metadata_ or {},
        "created_at": a.created_at,
    } for a, k, name, avatar in rows]
    nxt = (rows[-1][0].created_at, rows[-1][0].id) if more and rows else None
    return out, nxt


async def run_days(db: AsyncSession, space: Space, w: Window, *, agent_id: str | None = None,
                   actor_id: str | None = None) -> list[dict]:
    """Runs (failed, succeeded) on each day of *w* that had any, newest first."""
    day = func.date(func.timezone(w.tz, Run.created_at))
    where = [*_own_runs(), *_space_runs(space), Run.created_at >= w.since, Run.created_at < w.until]
    if agent_id:
        where.append(Run.agent_id == agent_id)
    if actor_id:
        where.append(Run.user_id == actor_id)
    rows = (await db.execute(
        select(day.label("day"), func.count(), func.count().filter(Run.status.in_(FAILED)),
               func.count().filter(Run.status == RunStatus.SUCCESS))
        .select_from(Run).join(Agent, Agent.id == Run.agent_id)
        .where(*where).group_by(day).order_by(day.desc())
    )).all()
    return [{"date": d.isoformat(), "runs": n, "failed": f, "succeeded": ok} for d, n, f, ok in rows]


# ── The period at a glance (docs/ACTIVITY_PLAN.md §10, direction B) ──

STREAK = 3          # runs failed in a row before an agent "needs a look"
ATTENTION = 6       # lines at most


async def summary(db: AsyncSession, space: Space, w: Window, *, agent_id: str | None = None,
                  actor_id: str | None = None) -> dict:
    """How many changes, to how many things, of each kind, and (in an
    organization) by whom — the filters but the kind applied, so each kind
    says what choosing it would show."""
    kind_sql = _kind_sql()
    where = [_in_space(space), Activity.created_at >= w.since, Activity.created_at < w.until, kind_sql.is_not(None)]
    if not sees_access(space):
        where.append(kind_sql != "access")
    if agent_id:
        where.append(Activity.agent_id == agent_id)
    by_kind = dict((await db.execute(
        select(kind_sql, func.count()).where(*where, *([Activity.actor_id == actor_id] if actor_id else []))
        .group_by(kind_sql))).all())
    thing = func.coalesce(Activity.agent_id, Activity.target_id, Activity.id)
    things = (await db.execute(
        select(func.count(func.distinct(thing))).where(*where, *([Activity.actor_id == actor_id] if actor_id else []))
    )).scalar_one()
    people = None
    if space.org_id:
        rows = (await db.execute(
            select(User.id, User.name, func.count()).select_from(Activity).join(User, User.id == Activity.actor_id)
            .where(*where).group_by(User.id, User.name).order_by(func.count().desc()).limit(20))).all()
        people = [{"id": i, "name": n, "changes": c} for i, n, c in rows]
    return {"changes": sum(by_kind.values()), "things": things,
            "by_kind": {k: by_kind.get(k, 0) for k in KINDS if k != "access" or sees_access(space)},
            "people": people}


def _agents_in(space: Space):
    return Agent.org_id.is_(None) & (Agent.user_id == space.user_id) if space.org_id is None \
        else Agent.org_id == space.org_id


async def attention(db: AsyncSession, space: Space, w: Window, *, agent_id: str | None = None) -> list[dict]:
    """What needs a look, as it stands: agents whose every run has failed
    since some point in the period (STREAK or more), documents that couldn't
    be loaded in it, schedules and webhook callbacks Heedpilot paused. Only
    what the viewer may see; nothing when nothing is wrong."""
    from app.core.run_reasons import reason_sql
    from app.models.agent_schedule import AgentSchedule
    from app.models.agent_webhook import AgentWebhook
    from app.models.kb_document import KBDocument, KBDocumentStatus
    from app.models.knowledge_base import KnowledgeBase
    from app.workers.schedule_runner import PAUSED_ACCESS, PAUSED_FAILURES
    out: list[dict] = []

    # Every run since … failed: failures after the agent's last success in the period.
    runs = [*_own_runs(), *_space_runs(space), Run.created_at >= w.since, Run.created_at < w.until]
    if agent_id:
        runs.append(Run.agent_id == agent_id)
    last_ok = (select(Run.agent_id.label("agent_id"), func.max(Run.created_at).label("at"))
               .select_from(Run).join(Agent, Agent.id == Run.agent_id)
               .where(*runs, Run.status == RunStatus.SUCCESS).group_by(Run.agent_id).subquery())
    streaks = (await db.execute(
        select(Agent.id, Agent.name, func.count(), func.min(Run.created_at),
               func.mode().within_group(reason_sql()))
        .select_from(Run).join(Agent, Agent.id == Run.agent_id)
        .outerjoin(last_ok, last_ok.c.agent_id == Run.agent_id)
        .where(*runs, Run.status.in_(FAILED), or_(last_ok.c.at.is_(None), Run.created_at > last_ok.c.at))
        .group_by(Agent.id, Agent.name).having(func.count() >= STREAK)
        .order_by(func.count().desc()).limit(3))).all()
    out += [{"kind": "failing_agent", "agent_id": i, "name": n, "runs": c, "since": s, "reason": r}
            for i, n, c, s, r in streaks]

    if not agent_id:
        kb_space = (KnowledgeBase.org_id.is_(None) & (KnowledgeBase.user_id == space.user_id)
                    if space.org_id is None else KnowledgeBase.org_id == space.org_id)
        docs = (await db.execute(
            select(KnowledgeBase.id, KnowledgeBase.name, func.count())
            .select_from(KBDocument).join(KnowledgeBase, KnowledgeBase.id == KBDocument.kb_id)
            # By when it was added: status_at was first filled in long after older ones failed.
            .where(kb_space, KnowledgeBase.is_active.is_(True), KBDocument.status == KBDocumentStatus.ERROR,
                   KBDocument.created_at >= w.since, KBDocument.created_at < w.until)
            .group_by(KnowledgeBase.id, KnowledgeBase.name).order_by(func.count().desc()).limit(3))).all()
        out += [{"kind": "documents_failed", "kb_id": i, "name": n, "count": c} for i, n, c in docs]

    mine = [] if space.everyone else [AgentSchedule.user_id == space.user_id]
    paused = (await db.execute(
        select(AgentSchedule.id, AgentSchedule.name, AgentSchedule.cron_expression, AgentSchedule.paused_reason,
               Agent.id, Agent.name)
        .select_from(AgentSchedule).join(Agent, Agent.id == AgentSchedule.agent_id)
        .where(_agents_in(space), Agent.is_active.is_(True), AgentSchedule.is_active.is_(False),
               AgentSchedule.paused_reason.in_((PAUSED_FAILURES, PAUSED_ACCESS)), *mine,
               *([Agent.id == agent_id] if agent_id else []))
        .order_by(AgentSchedule.updated_at.desc()).limit(3))).all()
    out += [{"kind": "schedule_paused", "schedule_id": s, "name": n, "cron": c,
             "why": "failures" if r == PAUSED_FAILURES else "access", "agent_id": a, "agent": an}
            for s, n, c, r, a, an in paused]

    mine = [] if space.everyone else [AgentWebhook.user_id == space.user_id]
    hooks = (await db.execute(
        select(AgentWebhook.id, Agent.id, Agent.name)
        .select_from(AgentWebhook).join(Agent, Agent.id == AgentWebhook.agent_id)
        .where(_agents_in(space), Agent.is_active.is_(True), AgentWebhook.is_active.is_(True),
               AgentWebhook.callback_paused_reason.is_not(None), *mine,
               *([Agent.id == agent_id] if agent_id else []))
        .limit(3))).all()
    out += [{"kind": "callback_paused", "webhook_id": h, "agent_id": a, "agent": n} for h, a, n in hooks]
    return out[:ATTENTION]
