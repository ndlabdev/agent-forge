import logging
import zoneinfo
from datetime import datetime, timezone

from croniter import croniter
from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, select, text, true, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_owned_agent, require_scope
from app.core.agent_access import Access, manages_org_of
from app.core.database import get_db
from app.core.rate_limit import check_rate_limit, run_rate_limit
from app.models.agent import Agent
from app.models.agent_schedule import AgentSchedule
from app.models.user import User
from app.schemas.responses import ScheduleListResponse, ScheduleResponse
from app.schemas.schedule import (
    ScheduleActive,
    ScheduleCreate,
    ScheduleOut,
    SchedulePreview,
    ScheduleReorder,
    ScheduleUpdate,
)

logger = logging.getLogger(__name__)

router = APIRouter()

_MAX_SCHEDULES_PER_AGENT = 5
# Every schedule of one person, across their agents.
_MAX_SCHEDULES_PER_USER = 50
_WRITES_PER_HOUR = 60


async def _limit_writes(user_id: str) -> None:
    await check_rate_limit(f"rl:schedule_write:{user_id}", limit=_WRITES_PER_HOUR, window_seconds=3600)


def _compute_next_run(cron_expr: str, tz_name: str) -> datetime:
    tz = zoneinfo.ZoneInfo(tz_name)
    now = datetime.now(tz)
    cron = croniter(cron_expr, now)
    return cron.get_next(datetime).astimezone(timezone.utc)


def _schedule_response(schedule: AgentSchedule) -> dict:
    return {
        "status": "success",
        "data": ScheduleOut.model_validate(schedule).model_dump(),
    }


async def _get_owned_schedule(
    schedule_id: str, agent_id: str, user_id: str, db: AsyncSession, *, org_owner_too: bool = False,
) -> AgentSchedule:
    """The user's own schedule — or, with org_owner_too, any schedule on an agent
    of an organization they own (to pause or delete it, never to run as someone else)."""
    whose = AgentSchedule.user_id == user_id
    if org_owner_too:
        agent = (await db.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()
        if agent is not None and await manages_org_of(db, agent, user_id):
            whose = true()
    result = await db.execute(
        select(AgentSchedule).where(
            and_(AgentSchedule.id == schedule_id, AgentSchedule.agent_id == agent_id, whose)
        )
    )
    schedule = result.scalar_one_or_none()
    if not schedule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SCHEDULE_NOT_FOUND", "message": "Schedule not found"},
        )
    return schedule



async def _note(db: AsyncSession, schedule: AgentSchedule, user_id: str, event: str, verb: str, **meta) -> None:
    """A change to a schedule, on the Activity page of its agent's space."""
    from app.utils.activity import record_activity
    agent = (await db.execute(select(Agent.org_id, Agent.name).where(Agent.id == schedule.agent_id))).one_or_none()
    if agent is None:
        return
    name = schedule.name or schedule.cron_expression
    await record_activity(db, org_id=agent.org_id, actor_id=user_id, event_type=event, target_type="schedule",
                          target_id=schedule.id, target_name=name, agent_id=schedule.agent_id,
                          summary=f"{verb} schedule {name} of {agent.name}",
                          metadata={"agent": agent.name, "cron": schedule.cron_expression,
                                    "timezone": schedule.timezone, **meta})

@router.get(
    "/{agent_id}/schedules",
    summary="List schedules for an agent",
    response_model=ScheduleListResponse,
)
async def list_schedules(
    agent_id: str,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=5, ge=1, le=50),
    current_user: User = Depends(require_scope("schedules:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_owned_agent(agent_id, current_user.id, db, need=Access.AUTOMATE)

    # Your own schedules; an organization's owner sees everyone's on its agents.
    if await manages_org_of(db, agent, current_user.id):
        base = AgentSchedule.agent_id == agent_id
    else:
        base = and_(AgentSchedule.agent_id == agent_id, AgentSchedule.user_id == current_user.id)

    total = (await db.execute(select(func.count()).select_from(AgentSchedule).where(base))).scalar() or 0

    offset = (page - 1) * limit
    result = await db.execute(
        select(AgentSchedule)
        .where(base)
        .order_by(AgentSchedule.position.asc(), AgentSchedule.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    schedules = result.scalars().all()

    # Whose, when it isn't yours.
    others = {s.user_id for s in schedules if s.user_id != current_user.id}
    names = {}
    if others:
        names = {u.id: u.name or u.email for u in (await db.execute(
            select(User.id, User.name, User.email).where(User.id.in_(others)))).all()}
    data = []
    for s in schedules:
        out = ScheduleOut.model_validate(s).model_dump()
        out["owner_name"] = names.get(s.user_id)
        data.append(out)
    return {
        "status": "success",
        "data": data,
        "meta": {"total": total, "page": page, "limit": limit},
    }


@router.post("/{agent_id}/schedules/preview", summary="The next times a schedule would run")
async def preview_schedule(
    agent_id: str,
    body: SchedulePreview,
    current_user: User = Depends(require_scope("schedules:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The next three times (in the schedule's time zone and UTC) and the task
    as its next run would get it. The cron is checked as when it is saved."""
    await check_rate_limit(f"rl:schedule_preview:{current_user.id}", limit=120, window_seconds=60)
    await get_owned_agent(agent_id, current_user.id, db, need=Access.AUTOMATE)
    from app.workers.schedule_runner import last_success_at, render_task
    tz = zoneinfo.ZoneInfo(body.timezone)
    it = croniter(body.cron_expression, datetime.now(tz))
    times = [it.get_next(datetime) for _ in range(3)]
    last = None
    if body.schedule_id:
        schedule = await _get_owned_schedule(body.schedule_id, agent_id, current_user.id, db)
        last = await last_success_at(db, schedule.id)
    return {"status": "success", "data": {
        "next_runs": [{"local": t.isoformat(), "utc": t.astimezone(timezone.utc).isoformat()} for t in times],
        "task": render_task(body.task_description, body.timezone, times[0], last),
    }}


@router.post("/{agent_id}/schedules/{schedule_id}/run", status_code=status.HTTP_201_CREATED,
             summary="Run a schedule's task now")
async def run_schedule_now(
    agent_id: str,
    schedule_id: str,
    current_user: User = Depends(require_scope("runs:create")),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(run_rate_limit),
) -> dict:
    """A run of the schedule's task now, as any run of yours (the same checks,
    limits and credits) — counted as the schedule's. Its next time is unchanged."""
    schedule = await _get_owned_schedule(schedule_id, agent_id, current_user.id, db)
    from app.api.v1.runs import _preflight_and_create_run, _run_response
    from app.workers.schedule_runner import last_success_at, render_task
    task = render_task(schedule.task_description, schedule.timezone, datetime.now(timezone.utc),
                       await last_success_at(db, schedule.id))
    run = await _preflight_and_create_run(agent_id, task, current_user, db, schedule_id=schedule.id)
    # Counted as the schedule's (its next time is unchanged).
    await db.execute(update(AgentSchedule).where(AgentSchedule.id == schedule_id).values(
        total_runs=AgentSchedule.total_runs + 1, last_run_at=func.now()))
    await db.commit()
    return _run_response(run)


@router.post(
    "/{agent_id}/schedules",
    status_code=status.HTTP_201_CREATED,
    summary="Create a schedule for an agent",
    response_model=ScheduleResponse,
)
async def create_schedule(
    agent_id: str,
    body: ScheduleCreate,
    current_user: User = Depends(require_scope("schedules:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _limit_writes(current_user.id)
    await get_owned_agent(agent_id, current_user.id, db, need=Access.AUTOMATE)

    # Counted under a lock: two creates at once can't both pass the limits.
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"schedules:{current_user.id}"})
    owned = (await db.execute(select(func.count()).select_from(AgentSchedule).where(
        AgentSchedule.user_id == current_user.id))).scalar() or 0
    if owned >= _MAX_SCHEDULES_PER_USER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "SCHEDULE_LIMIT", "message": f"Maximum {_MAX_SCHEDULES_PER_USER} schedules per account"},
        )

    # Limit schedules per agent + get max position in one query
    agg_result = await db.execute(
        select(
            func.count(),
            func.coalesce(func.max(AgentSchedule.position), -1),
        )
        .select_from(AgentSchedule)
        .where(
            AgentSchedule.agent_id == agent_id,
            AgentSchedule.user_id == current_user.id,
        )
    )
    row = agg_result.one()
    current_count = row[0] or 0
    max_position = row[1]

    if current_count >= _MAX_SCHEDULES_PER_AGENT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "SCHEDULE_LIMIT",
                "message": f"Maximum {_MAX_SCHEDULES_PER_AGENT} schedules per agent",
            },
        )

    next_run = _compute_next_run(body.cron_expression, body.timezone)
    next_position = max_position + 1

    schedule = AgentSchedule(
        agent_id=agent_id,
        user_id=current_user.id,
        name=body.name,
        deliver=body.deliver,
        deliver_on=body.deliver_on,
        cron_expression=body.cron_expression,
        task_description=body.task_description,
        timezone=body.timezone,
        next_run_at=next_run,
        position=next_position,
    )
    db.add(schedule)
    await db.flush()
    await _note(db, schedule, current_user.id, "schedule.created", "added")
    await db.commit()
    await db.refresh(schedule)

    return _schedule_response(schedule)


@router.patch(
    "/{agent_id}/schedules/reorder",
    summary="Reorder schedules",
    response_model=ScheduleListResponse,
)
async def reorder_schedules(
    agent_id: str,
    body: ScheduleReorder,
    current_user: User = Depends(require_scope("schedules:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db, need=Access.AUTOMATE)

    base = and_(AgentSchedule.agent_id == agent_id, AgentSchedule.user_id == current_user.id)
    result = await db.execute(select(AgentSchedule).where(base))
    schedules_map = {s.id: s for s in result.scalars().all()}

    if set(body.schedule_ids) != set(schedules_map.keys()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_SCHEDULE_IDS", "message": "Must include all schedule IDs"},
        )

    for idx, sid in enumerate(body.schedule_ids):
        schedules_map[sid].position = idx

    await db.commit()

    ordered = [schedules_map[sid] for sid in body.schedule_ids]
    return {
        "status": "success",
        "data": [ScheduleOut.model_validate(s).model_dump() for s in ordered],
        "meta": {"total": len(ordered), "page": 1, "limit": len(ordered)},
    }


@router.put(
    "/{agent_id}/schedules/{schedule_id}",
    summary="Update a schedule",
    response_model=ScheduleResponse,
)
async def update_schedule(
    agent_id: str,
    schedule_id: str,
    body: ScheduleUpdate,
    current_user: User = Depends(require_scope("schedules:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _limit_writes(current_user.id)
    schedule = await _get_owned_schedule(schedule_id, agent_id, current_user.id, db)

    updates = body.model_dump(exclude_unset=True)
    changed = sorted(f for f, v in updates.items() if (v is not None or f == "name") and getattr(schedule, f) != v)
    for field, value in updates.items():
        # Only the name may be cleared; a null for anything else changes nothing.
        if value is not None or field == "name":
            setattr(schedule, field, value)
    if changed:
        await _note(db, schedule, current_user.id, "schedule.updated", "edited", changed=changed)

    # Recompute next_run_at if cron or timezone changed
    if "cron_expression" in updates or "timezone" in updates:
        schedule.next_run_at = _compute_next_run(
            schedule.cron_expression, schedule.timezone
        )

    await db.commit()
    await db.refresh(schedule)

    return _schedule_response(schedule)


@router.delete(
    "/{agent_id}/schedules/{schedule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a schedule",
)
async def delete_schedule(
    agent_id: str,
    schedule_id: str,
    current_user: User = Depends(require_scope("schedules:write")),
    db: AsyncSession = Depends(get_db),
) -> None:
    await _limit_writes(current_user.id)
    schedule = await _get_owned_schedule(schedule_id, agent_id, current_user.id, db, org_owner_too=True)
    await _note(db, schedule, current_user.id, "schedule.deleted", "deleted")
    await db.delete(schedule)
    await db.commit()


@router.patch(
    "/{agent_id}/schedules/{schedule_id}/toggle",
    summary="Pause or resume a schedule",
    response_model=ScheduleResponse,
)
async def toggle_schedule(
    agent_id: str,
    schedule_id: str,
    body: ScheduleActive | None = Body(default=None),
    current_user: User = Depends(require_scope("schedules:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Pause or resume — say which (`is_active`); without a body it flips, as before.
    An organization's owner may pause anyone's schedule on its agents; only its
    maker resumes it, and only while they may still use the agent."""
    await _limit_writes(current_user.id)
    schedule = await _get_owned_schedule(schedule_id, agent_id, current_user.id, db, org_owner_too=True)
    want = (not schedule.is_active) if body is None or body.is_active is None else body.is_active

    if want and not schedule.is_active:
        if schedule.user_id != current_user.id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, {
                "code": "NOT_YOUR_SCHEDULE", "message": "Only the person who made this schedule can resume it"})
        from app.core.agent_access import can_run_unattended
        agent = (await db.execute(select(Agent).where(Agent.id == agent_id, Agent.is_active.is_(True)))).scalar_one_or_none()
        if agent is None or not await can_run_unattended(db, schedule.user_id, agent):
            raise HTTPException(status.HTTP_403_FORBIDDEN, {
                "code": "NO_ACCESS", "message": "You no longer have access to this agent"})
        schedule.is_active = True
        schedule.next_run_at = _compute_next_run(schedule.cron_expression, schedule.timezone)
        # A fresh start: what paused it is behind it.
        schedule.consecutive_failures = 0
        schedule.paused_reason = None
        schedule.paused_detail = None
        schedule.skip_notified = False
        await _note(db, schedule, current_user.id, "schedule.resumed", "resumed")
    elif not want and schedule.is_active:
        schedule.is_active = False
        schedule.next_run_at = None
        schedule.paused_reason = None  # paused by a person
        await _note(db, schedule, current_user.id, "schedule.paused", "paused")

    await db.commit()
    await db.refresh(schedule)

    return _schedule_response(schedule)
