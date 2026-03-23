"""Admin alert rule management endpoints."""

import math

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.alert_rule import AlertRule
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.schemas.admin import (
    AdminAlertRuleOut,
    AlertRuleSortField,
    SortOrder,
)

router = APIRouter()

SORT_FIELD_MAP = {
    AlertRuleSortField.NAME: AlertRule.name,
    AlertRuleSortField.CREATED_AT: AlertRule.created_at,
}


@router.get("")
async def list_alert_rules(
    # ── Search ────────────────────────────────────────────
    search: str | None = Query(None, max_length=200, description="Search by name"),
    # ── Filters ───────────────────────────────────────────
    is_active: bool | None = Query(None, description="Filter by active status"),
    owner_email: str | None = Query(None, max_length=200, description="Search by owner email"),
    metric: str | None = Query(None, max_length=100, description="Filter by metric type"),
    # ── Sorting ───────────────────────────────────────────
    sort_by: AlertRuleSortField = Query(AlertRuleSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    # ── Pagination ────────────────────────────────────────
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    # ── Auth ──────────────────────────────────────────────
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all alert rules with filtering, sorting, and pagination."""

    query = (
        select(AlertRule, User.email.label("owner_email"))
        .join(User, AlertRule.user_id == User.id)
    )

    # ── Apply filters ─────────────────────────────────────
    filters = []

    if search:
        pattern = f"%{escape_like(search)}%"
        filters.append(AlertRule.name.ilike(pattern))

    if is_active is not None:
        filters.append(AlertRule.is_active == is_active)

    if owner_email:
        filters.append(User.email.ilike(f"%{escape_like(owner_email)}%"))

    if metric:
        filters.append(AlertRule.metric == metric)

    if filters:
        query = query.where(*filters)

    # ── Total count ───────────────────────────────────────
    count_query = select(func.count()).select_from(
        select(AlertRule.id)
        .join(User, AlertRule.user_id == User.id)
        .subquery()
    )
    if filters:
        count_query = select(func.count()).select_from(
            select(AlertRule.id)
            .join(User, AlertRule.user_id == User.id)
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

    query = query.order_by(order_clause, AlertRule.id.desc())

    # ── Offset pagination ─────────────────────────────────
    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit)

    result = await db.execute(query)
    rows = result.all()

    items = [
        AdminAlertRuleOut(
            id=row.AlertRule.id,
            name=row.AlertRule.name,
            metric=row.AlertRule.metric,
            operator=row.AlertRule.operator,
            threshold=row.AlertRule.threshold,
            window_minutes=row.AlertRule.window_minutes,
            is_active=row.AlertRule.is_active,
            last_triggered_at=row.AlertRule.last_triggered_at,
            owner_email=row.owner_email,
            user_id=row.AlertRule.user_id,
            created_at=row.AlertRule.created_at,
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
