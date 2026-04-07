"""Admin schedule management endpoints (view-only)."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.agent import Agent
from app.models.agent_schedule import AgentSchedule
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.utils.admin_pagination import paginated_list, paginated_response
from app.schemas.admin import (
    AdminScheduleDetail,
    AdminScheduleOut,
    ScheduleSortField,
    SortOrder,
)

router = APIRouter()

SORT_FIELD_MAP = {
    ScheduleSortField.CREATED_AT: AgentSchedule.created_at,
    ScheduleSortField.NEXT_RUN_AT: AgentSchedule.next_run_at,
}


@router.get("")
async def list_schedules(
    search: str | None = Query(None, max_length=200, description="Search by agent name"),
    is_active: bool | None = Query(None, description="Filter by active status"),
    owner_email: str | None = Query(None, max_length=200, description="Search by owner email"),
    sort_by: ScheduleSortField = Query(ScheduleSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List all agent schedules with filtering, sorting, and pagination."""
    data_query = (
        select(AgentSchedule, Agent.name.label("agent_name"), User.email.label("owner_email"))
        .join(Agent, AgentSchedule.agent_id == Agent.id)
        .join(User, AgentSchedule.user_id == User.id)
    )
    count_base = (
        select(AgentSchedule.id)
        .join(Agent, AgentSchedule.agent_id == Agent.id)
        .join(User, AgentSchedule.user_id == User.id)
    )

    filters: list = []
    if search:
        filters.append(Agent.name.ilike(f"%{escape_like(search)}%"))
    if is_active is not None:
        filters.append(AgentSchedule.is_active == is_active)
    if owner_email:
        filters.append(User.email.ilike(f"%{escape_like(owner_email)}%"))

    rows, total = await paginated_list(
        db,
        data_query=data_query,
        count_base=count_base,
        filters=filters,
        sort_column=SORT_FIELD_MAP[sort_by],
        sort_order=sort_order,
        tiebreaker=AgentSchedule.id,
        page=page,
        limit=limit,
    )

    items = [
        AdminScheduleOut(
            id=row.AgentSchedule.id,
            agent_id=row.AgentSchedule.agent_id,
            agent_name=row.agent_name,
            cron_expression=row.AgentSchedule.cron_expression,
            task_description=row.AgentSchedule.task_description,
            timezone=row.AgentSchedule.timezone,
            is_active=row.AgentSchedule.is_active,
            next_run_at=row.AgentSchedule.next_run_at,
            last_run_at=row.AgentSchedule.last_run_at,
            total_runs=row.AgentSchedule.total_runs,
            owner_email=row.owner_email,
            user_id=row.AgentSchedule.user_id,
            created_at=row.AgentSchedule.created_at,
        )
        for row in rows
    ]

    return paginated_response(items, page=page, limit=limit, total=total)


@router.get("/{schedule_id}")
async def get_schedule(
    schedule_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(AgentSchedule, Agent.name.label("agent_name"), User.email.label("owner_email"))
        .join(Agent, AgentSchedule.agent_id == Agent.id)
        .join(User, AgentSchedule.user_id == User.id)
        .where(AgentSchedule.id == schedule_id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SCHEDULE_NOT_FOUND", "message": "Schedule not found"},
        )

    schedule = row.AgentSchedule
    return {
        "status": "success",
        "data": AdminScheduleDetail(
            id=schedule.id, agent_id=schedule.agent_id, agent_name=row.agent_name,
            cron_expression=schedule.cron_expression,
            task_description=schedule.task_description,
            timezone=schedule.timezone, is_active=schedule.is_active,
            next_run_at=schedule.next_run_at, last_run_at=schedule.last_run_at,
            total_runs=schedule.total_runs, owner_email=row.owner_email,
            user_id=schedule.user_id, created_at=schedule.created_at,
            position=schedule.position, updated_at=schedule.updated_at,
        ),
    }
