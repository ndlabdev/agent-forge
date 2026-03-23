"""Admin A/B test management endpoints."""

import math

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.ab_test import ABTest
from app.models.agent import Agent
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.schemas.admin import (
    AdminABTestOut,
    ABTestSortField,
    SortOrder,
)

router = APIRouter()

SORT_FIELD_MAP = {
    ABTestSortField.STATUS: ABTest.status,
    ABTestSortField.CREATED_AT: ABTest.created_at,
}


@router.get("")
async def list_ab_tests(
    # ── Search ────────────────────────────────────────────
    search: str | None = Query(None, max_length=200, description="Search by agent name"),
    # ── Filters ───────────────────────────────────────────
    status_filter: str | None = Query(None, alias="status", max_length=50, description="Filter by status"),
    owner_email: str | None = Query(None, max_length=200, description="Search by owner email"),
    # ── Sorting ───────────────────────────────────────────
    sort_by: ABTestSortField = Query(ABTestSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    # ── Pagination ────────────────────────────────────────
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    # ── Auth ──────────────────────────────────────────────
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all A/B tests with filtering, sorting, and pagination."""

    query = (
        select(ABTest, Agent.name.label("agent_name"), User.email.label("owner_email"))
        .join(Agent, ABTest.agent_id == Agent.id)
        .join(User, ABTest.user_id == User.id)
    )

    # ── Apply filters ─────────────────────────────────────
    filters = []

    if search:
        pattern = f"%{escape_like(search)}%"
        filters.append(Agent.name.ilike(pattern))

    if status_filter:
        filters.append(ABTest.status == status_filter)

    if owner_email:
        filters.append(User.email.ilike(f"%{escape_like(owner_email)}%"))

    if filters:
        query = query.where(*filters)

    # ── Total count ───────────────────────────────────────
    count_query = select(func.count()).select_from(
        select(ABTest.id)
        .join(Agent, ABTest.agent_id == Agent.id)
        .join(User, ABTest.user_id == User.id)
        .subquery()
    )
    if filters:
        count_query = select(func.count()).select_from(
            select(ABTest.id)
            .join(Agent, ABTest.agent_id == Agent.id)
            .join(User, ABTest.user_id == User.id)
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

    query = query.order_by(order_clause, ABTest.id.desc())

    # ── Offset pagination ─────────────────────────────────
    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit)

    result = await db.execute(query)
    rows = result.all()

    items = [
        AdminABTestOut(
            id=row.ABTest.id,
            agent_id=row.ABTest.agent_id,
            agent_name=row.agent_name,
            name=row.ABTest.name,
            status=row.ABTest.status,
            variant_count=row.ABTest.variant_count,
            total_runs=row.ABTest.total_runs,
            completed_runs=row.ABTest.completed_runs,
            owner_email=row.owner_email,
            user_id=row.ABTest.user_id,
            created_at=row.ABTest.created_at,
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
