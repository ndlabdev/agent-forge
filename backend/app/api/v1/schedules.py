import logging
import zoneinfo
from datetime import datetime, timezone

from croniter import croniter
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_owned_agent, require_scope
from app.core.database import get_db
from app.models.agent_schedule import AgentSchedule
from app.models.user import User
from app.schemas.responses import ScheduleListResponse, ScheduleResponse
from app.schemas.schedule import ScheduleCreate, ScheduleOut, ScheduleReorder, ScheduleUpdate

logger = logging.getLogger(__name__)

router = APIRouter()

_MAX_SCHEDULES_PER_AGENT = 5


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
    schedule_id: str, agent_id: str, user_id: str, db: AsyncSession
) -> AgentSchedule:
    result = await db.execute(
        select(AgentSchedule).where(
            and_(
                AgentSchedule.id == schedule_id,
                AgentSchedule.agent_id == agent_id,
                AgentSchedule.user_id == user_id,
            )
        )
    )
    schedule = result.scalar_one_or_none()
    if not schedule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SCHEDULE_NOT_FOUND", "message": "Schedule not found"},
        )
    return schedule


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
    await get_owned_agent(agent_id, current_user.id, db)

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

    return {
        "status": "success",
        "data": [ScheduleOut.model_validate(s).model_dump() for s in schedules],
        "meta": {"total": total, "page": page, "limit": limit},
    }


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
    await get_owned_agent(agent_id, current_user.id, db)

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
        cron_expression=body.cron_expression,
        task_description=body.task_description,
        timezone=body.timezone,
        next_run_at=next_run,
        position=next_position,
    )
    db.add(schedule)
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
    await get_owned_agent(agent_id, current_user.id, db)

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
    schedule = await _get_owned_schedule(schedule_id, agent_id, current_user.id, db)

    updates = body.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(schedule, field, value)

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
    schedule = await _get_owned_schedule(schedule_id, agent_id, current_user.id, db)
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
    current_user: User = Depends(require_scope("schedules:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    schedule = await _get_owned_schedule(schedule_id, agent_id, current_user.id, db)

    schedule.is_active = not schedule.is_active

    if schedule.is_active:
        schedule.next_run_at = _compute_next_run(
            schedule.cron_expression, schedule.timezone
        )
    else:
        schedule.next_run_at = None

    await db.commit()
    await db.refresh(schedule)

    return _schedule_response(schedule)


