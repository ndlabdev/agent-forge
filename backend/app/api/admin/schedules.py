"""Admin schedule management endpoints (view-only)."""

import math

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.agent import Agent
from app.models.agent_schedule import AgentSchedule
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.schemas.admin import (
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
    # ── Search ────────────────────────────────────────────
    search: str | None = Query(None, max_length=200, description="Search by agent name"),
    # ── Filters ───────────────────────────────────────────
    is_active: bool | None = Query(None, description="Filter by active status"),
    owner_email: str | None = Query(None, max_length=200, description="Search by owner email"),
    # ── Sorting ───────────────────────────────────────────
    sort_by: ScheduleSortField = Query(ScheduleSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    # ── Pagination ────────────────────────────────────────
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    # ── Auth ──────────────────────────────────────────────
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all agent schedules with filtering, sorting, and pagination."""

    query = (
        select(AgentSchedule, Agent.name.label("agent_name"), User.email.label("owner_email"))
        .join(Agent, AgentSchedule.agent_id == Agent.id)
        .join(User, AgentSchedule.user_id == User.id)
    )

    # ── Apply filters ─────────────────────────────────────
    filters = []

    if search:
        pattern = f"%{escape_like(search)}%"
        filters.append(Agent.name.ilike(pattern))

    if is_active is not None:
        filters.append(AgentSchedule.is_active == is_active)

    if owner_email:
        filters.append(User.email.ilike(f"%{escape_like(owner_email)}%"))

    if filters:
        query = query.where(*filters)

    # ── Total count ───────────────────────────────────────
    count_query = select(func.count()).select_from(
        select(AgentSchedule.id)
        .join(Agent, AgentSchedule.agent_id == Agent.id)
        .join(User, AgentSchedule.user_id == User.id)
        .subquery()
    )
    if filters:
        count_query = select(func.count()).select_from(
            select(AgentSchedule.id)
            .join(Agent, AgentSchedule.agent_id == Agent.id)
            .join(User, AgentSchedule.user_id == User.id)
            .where(*filters)
            .subquery()
        )
    total = await db.scalar(count_query) or 0

    # ── Sorting ───────────────────────────────────────────
    sort_column = SORT_FIELD_MAP[sort_by]

    if sort_order == SortOrder.ASC:
        order_clause = sort_column.asc().nullslast()
    else:
        order_clause = sort_column.desc().nullslast()

    query = query.order_by(order_clause, AgentSchedule.id.desc())

    # ── Offset pagination ─────────────────────────────────
    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit)

    result = await db.execute(query)
    rows = result.all()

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

    total_pages = math.ceil(total / limit) if total > 0 else 1

    return {
        "status": "success",
        "data": items,
        "meta": {
            "page": page,
            "limit": limit,
            "total": total,
            "total_pages": total_pages,
        },
    }
