"""Admin run monitoring endpoints."""

import math
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.agent import Agent
from app.models.run import Run
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.schemas.admin import (
    AdminRunOut,
    RunSortField,
    SortOrder,
)

router = APIRouter()

# Mapping of sort field enum to SQLAlchemy columns
SORT_FIELD_MAP = {
    RunSortField.STATUS: Run.status,
    RunSortField.MODEL: Run.model_used,
    RunSortField.TOTAL_TOKENS: Run.total_tokens,
    RunSortField.TOTAL_COST: Run.total_cost,
    RunSortField.CREDITS_USED: Run.credits_used,
    RunSortField.DURATION_MS: Run.duration_ms,
    RunSortField.CREATED_AT: Run.created_at,
}


@router.get("")
async def list_runs(
    # ── Search ────────────────────────────────────────────
    search: str | None = Query(None, max_length=200, description="Search by task content or owner email"),
    # ── Filters ───────────────────────────────────────────
    status_filter: str | None = Query(None, alias="status", description="Filter by run status"),
    model: str | None = Query(None, description="Filter by model used"),
    user_id: str | None = Query(None, description="Filter by user ID"),
    agent_id: str | None = Query(None, description="Filter by agent ID"),
    owner_email: str | None = Query(None, max_length=200, description="Search by owner email"),
    credits_min: int | None = Query(None, ge=0, description="Minimum credits used"),
    credits_max: int | None = Query(None, ge=0, description="Maximum credits used"),
    created_from: datetime | None = Query(None, description="Created after this date"),
    created_to: datetime | None = Query(None, description="Created before this date"),
    # ── Sorting ───────────────────────────────────────────
    sort_by: RunSortField = Query(RunSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    # ── Pagination ────────────────────────────────────────
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    # ── Auth ──────────────────────────────────────────────
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all runs with advanced filtering, sorting, and pagination."""

    query = (
        select(Run, User.email.label("owner_email"), Agent.name.label("agent_name"))
        .join(User, Run.user_id == User.id)
        .join(Agent, Run.agent_id == Agent.id)
    )

    # ── Apply filters ─────────────────────────────────────
    filters = []

    if search:
        pattern = f"%{escape_like(search)}%"
        filters.append(
            or_(Run.task.ilike(pattern), User.email.ilike(pattern))
        )

    if status_filter:
        filters.append(Run.status == status_filter)

    if model:
        filters.append(Run.model_used == model)

    if user_id:
        filters.append(Run.user_id == user_id)

    if agent_id:
        filters.append(Run.agent_id == agent_id)

    if owner_email:
        filters.append(User.email.ilike(f"%{escape_like(owner_email)}%"))

    if credits_min is not None:
        filters.append(Run.credits_used >= credits_min)

    if credits_max is not None:
        filters.append(Run.credits_used <= credits_max)

    if created_from is not None:
        filters.append(Run.created_at >= created_from)

    if created_to is not None:
        filters.append(Run.created_at <= created_to)

    if filters:
        query = query.where(*filters)

    # ── Total count (with filters applied) ────────────────
    count_base = select(Run.id).join(User, Run.user_id == User.id).join(Agent, Run.agent_id == Agent.id)
    if filters:
        count_base = count_base.where(*filters)
    count_query = select(func.count()).select_from(count_base.subquery())
    total = await db.scalar(count_query) or 0

    # ── Sorting ───────────────────────────────────────────
    sort_column = SORT_FIELD_MAP[sort_by]

    if sort_order == SortOrder.ASC:
        order_clause = sort_column.asc().nullslast()
    else:
        order_clause = sort_column.desc().nullslast()

    query = query.order_by(order_clause, Run.id.desc())

    # ── Offset pagination ─────────────────────────────────
    from app.utils.pagination import enforce_offset_cap
    enforce_offset_cap(page, limit)
    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit)

    result = await db.execute(query)
    rows = result.all()

    runs_out = [
        AdminRunOut(
            id=row.Run.id,
            agent_id=row.Run.agent_id,
            agent_name=row.agent_name,
            status=row.Run.status,
            task=row.Run.task[:200] if row.Run.task else None,
            model_used=row.Run.model_used,
            total_tokens=row.Run.total_tokens,
            total_cost=float(row.Run.total_cost),
            credits_used=row.Run.credits_used,
            duration_ms=row.Run.duration_ms,
            owner_email=row.owner_email,
            created_at=row.Run.created_at,
        )
        for row in rows
    ]

    total_pages = math.ceil(total / limit) if total > 0 else 1

    return {
        "status": "success",
        "data": runs_out,
        "meta": {
            "page": page,
            "limit": limit,
            "total": total,
            "total_pages": total_pages,
        },
    }


@router.get("/{run_id}")
async def get_run(
    run_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get full run details including steps."""
    result = await db.execute(
        select(Run, User.email.label("owner_email"), Agent.name.label("agent_name"))
        .join(User, Run.user_id == User.id)
        .join(Agent, Run.agent_id == Agent.id)
        .where(Run.id == run_id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "RUN_NOT_FOUND", "message": "Run not found"},
        )

    run = row.Run
    return {
        "status": "success",
        "data": {
            "id": run.id,
            "agent_id": run.agent_id,
            "agent_name": row.agent_name,
            "user_id": run.user_id,
            "status": run.status,
            "task": run.task,
            "result": run.result,
            "error_message": run.error_message,
            "steps": run.steps,
            "model_used": run.model_used,
            "total_tokens": run.total_tokens,
            "total_cost": run.total_cost,
            "credits_used": run.credits_used,
            "duration_ms": run.duration_ms,
            "owner_email": row.owner_email,
            # Agent-to-agent delegation tree (null for ordinary top-level runs)
            "parent_run_id": run.parent_run_id,
            "root_run_id": run.root_run_id,
            "depth": run.depth,
            # Multi-modal attachments (images / audio / files)
            "attachments": run.attachments,
            "started_at": run.started_at,
            "completed_at": run.completed_at,
            "created_at": run.created_at,
        },
    }
