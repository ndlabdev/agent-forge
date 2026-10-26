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
