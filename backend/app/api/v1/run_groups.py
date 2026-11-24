"""The runs page, by piece of work (docs/RUNS_UI_PLAN.md §8).

One line per thing that happened, not per run: a list's rows are one line, a
conversation's turns one line, a schedule's runs of a day one line; a run on
its own is its own line. Days in the viewer's time zone, a few at a time.

And what needs you: runs waiting for your approval, schedules that keep
failing, what is running now.
"""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_scope
from app.core.activity import time_zone
from app.core.database import get_db
from app.core.run_access import own_runs
from app.models.agent import Agent
from app.models.agent_schedule import AgentSchedule
from app.models.chat import ChatMessage, ChatSession
from app.models.run import Run, RunStatus
from app.models.user import User

router = APIRouter()

# Days a page covers, from the newest one with a run in it.
DAYS_PER_PAGE = 7
# A schedule shows in "Needs you" after this many failures in a row.
FAILING_AFTER = 3
_FAILED = (RunStatus.ERROR, RunStatus.TIMEOUT)
_ERROR_CHARS = 160


def _filters(user_id: str, agent_id: str | None, q: str | None) -> list:
    """The runs the page lists: yours, on agents you still use; not an eval's
    cases, not a step's runs (they are under the run that made them)."""
    where = [own_runs(user_id), Run.origin.is_distinct_from("eval"), Run.parent_run_id.is_(None)]
    if agent_id:
        where.append(Run.agent_id == agent_id)
    if q and q.strip():
        from app.utils.query_helpers import escape_like
        where.append(Run.task.ilike(f"%{escape_like(q.strip())}%"))
    return where


def _parse_before(before: str | None) -> datetime | None:
    if not before:
        return None
    try:
        moment = datetime.fromisoformat(before)
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"code": "INVALID_DATE", "message": "before: an ISO moment"})
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


@router.get("/groups", summary="Runs by piece of work, a few days at a time")
async def list_run_groups(
    tz: str = Query(default="UTC", max_length=64, description="The viewer's time zone: its days"),
    before: str | None = Query(default=None, max_length=40, description="next_before of the page before"),
    agent_id: str | None = Query(default=None, max_length=50),
    q: str | None = Query(default=None, max_length=200, description="Only runs whose task contains this text"),
    current_user: User = Depends(require_scope("runs:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        zone = time_zone(tz)
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"code": "INVALID_TIME_ZONE", "message": "Unknown time zone"})
    where = _filters(current_user.id, agent_id, q)
    cursor = _parse_before(before)
    if cursor is not None:
        where.append(Run.created_at < cursor)

    newest = (await db.execute(select(func.max(Run.created_at)).where(*where))).scalar()
    if newest is None:
        return {"status": "success", "data": [], "meta": {"next_before": None}}
    # From the newest day with a run, DAYS_PER_PAGE days back (whole days, the viewer's).
    top = newest.astimezone(zone).date()
    since = datetime.combine(top - timedelta(days=DAYS_PER_PAGE - 1), time.min, tzinfo=zone)

    session = (
        select(ChatMessage.session_id).where(ChatMessage.run_id == Run.id).limit(1).correlate(Run).scalar_subquery()
    )
    day = func.date(func.timezone(literal(str(zone)), Run.created_at)).label("day")
    kind = case(
        (Run.batch_id.is_not(None), "list"),
        (session.is_not(None), "chat"),
        (Run.schedule_id.is_not(None), "schedule"),
        else_="run",
    ).label("kind")
    ref = case(
        (Run.batch_id.is_not(None), Run.batch_id),
        (session.is_not(None), session),
        (Run.schedule_id.is_not(None), Run.schedule_id),
        else_=Run.id,
    ).label("ref")
    inner = select(
        Run.id, Run.agent_id, Run.status, Run.task, Run.created_at, Run.credits_used, Run.error_message,
        day, kind, ref,
    ).where(*where, Run.created_at >= since).subquery()
    failed = inner.c.status.in_(_FAILED)
    rows = (await db.execute(
        select(
            inner.c.day, inner.c.kind, inner.c.ref, inner.c.agent_id, Agent.name.label("agent_name"),
            func.count().label("runs"),
            func.count().filter(inner.c.status == RunStatus.SUCCESS).label("done"),
            func.count().filter(failed).label("failed"),
            func.count().filter(inner.c.status.in_(RunStatus.IN_PROGRESS)).label("running"),
            func.count().filter(inner.c.status == RunStatus.WAITING_APPROVAL).label("waiting"),
            func.count().filter(inner.c.status == RunStatus.CANCELLED).label("stopped"),
            func.coalesce(func.sum(inner.c.credits_used), 0).label("credits"),
            func.min(inner.c.created_at).label("first_at"),
            func.max(inner.c.created_at).label("last_at"),
            # A run on its own: what was asked, and its id.
            func.max(inner.c.task).label("task"),
            func.max(inner.c.id).label("run_id"),
            # One of its errors, for a line that failed (a day's runs of one schedule fail alike).
            func.max(func.left(inner.c.error_message, _ERROR_CHARS)).filter(failed).label("error"),
        )
        .join(Agent, Agent.id == inner.c.agent_id)
        .group_by(inner.c.day, inner.c.kind, inner.c.ref, inner.c.agent_id, Agent.name)
        .order_by(inner.c.day.desc(), func.max(inner.c.created_at).desc())
    )).all()

    # Names: a conversation's title, a schedule's name.
    chats = {r.ref for r in rows if r.kind == "chat"}
    schedules = {r.ref for r in rows if r.kind == "schedule"}
    titles: dict[str, str] = {}
    if chats:
        titles.update((await db.execute(select(ChatSession.id, ChatSession.title).where(ChatSession.id.in_(chats)))).all())
    if schedules:
        for sid, name, task in (await db.execute(
                select(AgentSchedule.id, AgentSchedule.name, AgentSchedule.task_description)
                .where(AgentSchedule.id.in_(schedules)))).all():
            titles[sid] = name or task

    days: dict[str, dict] = {}
    for r in rows:
        key = r.day.isoformat()
        entry = days.setdefault(key, {"day": key, "runs": 0, "credits": 0, "failed": 0, "groups": []})
        entry["runs"] += r.runs
        entry["credits"] += int(r.credits)
        entry["failed"] += r.failed
        entry["groups"].append({
            "kind": r.kind, "ref": r.ref, "agent_id": r.agent_id, "agent_name": r.agent_name,
            "title": titles.get(r.ref) if r.kind in ("chat", "schedule") else (r.task if r.kind == "run" else None),
            "runs": r.runs, "done": r.done, "failed": r.failed, "running": r.running, "waiting": r.waiting,
            "stopped": r.stopped, "credits": int(r.credits), "error": r.error,
            "first_at": r.first_at, "last_at": r.last_at,
            "run_id": r.run_id if r.kind == "run" else None,
        })
    older = (await db.execute(select(func.max(Run.created_at)).where(*_filters(current_user.id, agent_id, q),
                                                                      Run.created_at < since))).scalar()
    return {"status": "success", "data": list(days.values()),
            "meta": {"next_before": since.isoformat() if older is not None else None}}


@router.get("/attention", summary="What needs you: approvals, failing schedules, running now")
async def runs_attention(
    current_user: User = Depends(require_scope("runs:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    mine = own_runs(current_user.id)
    waiting = (await db.execute(
        select(Run.id, Run.agent_id, Agent.name, Run.task, Run.created_at)
        .join(Agent, Agent.id == Run.agent_id)
        .where(mine, Run.status == RunStatus.WAITING_APPROVAL)
        .order_by(Run.created_at.desc()).limit(5)
    )).all()
    waiting_total = (await db.execute(
        select(func.count()).select_from(Run).where(mine, Run.status == RunStatus.WAITING_APPROVAL))).scalar_one()
    running = (await db.execute(
        select(func.count()).select_from(Run).where(mine, Run.status.in_(RunStatus.IN_PROGRESS)))).scalar_one()
    from app.core.agent_access import Access
    from app.core.run_access import agents_with
    failing = (await db.execute(
        select(AgentSchedule.id, AgentSchedule.agent_id, Agent.name, AgentSchedule.name.label("schedule_name"),
               AgentSchedule.task_description, AgentSchedule.consecutive_failures, AgentSchedule.next_run_at,
               func.left(Run.error_message, _ERROR_CHARS).label("error"))
        .join(Agent, Agent.id == AgentSchedule.agent_id)
        .outerjoin(Run, Run.id == AgentSchedule.last_run_id)
        .where(AgentSchedule.user_id == current_user.id, AgentSchedule.is_active.is_(True),
               AgentSchedule.consecutive_failures >= FAILING_AFTER,
               AgentSchedule.agent_id.in_(agents_with(current_user.id, Access.USE)))
        .order_by(AgentSchedule.consecutive_failures.desc()).limit(5)
    )).all()
    return {"status": "success", "data": {
        "waiting": [{"run_id": r.id, "agent_id": r.agent_id, "agent_name": r.name, "task": r.task[:200],
                     "since": r.created_at} for r in waiting],
        "waiting_total": waiting_total,
        "running": running,
        "failing_schedules": [{
            "schedule_id": r.id, "agent_id": r.agent_id, "agent_name": r.name,
            "title": r.schedule_name or r.task_description[:120], "failures": r.consecutive_failures,
            "error": r.error, "next_run_at": r.next_run_at,
        } for r in failing],
    }}
