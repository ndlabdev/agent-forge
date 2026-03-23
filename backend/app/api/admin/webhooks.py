"""Admin webhook management endpoints."""

import math

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.agent import Agent
from app.models.agent_webhook import AgentWebhook
from app.models.webhook_delivery import WebhookDelivery
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.schemas.admin import (
    AdminWebhookOut,
    WebhookSortField,
    SortOrder,
)

router = APIRouter()

SORT_FIELD_MAP = {
    WebhookSortField.CREATED_AT: AgentWebhook.created_at,
}


@router.get("")
async def list_webhooks(
    # ── Search ────────────────────────────────────────────
    search: str | None = Query(None, max_length=200, description="Search by agent name"),
    # ── Filters ───────────────────────────────────────────
    is_active: bool | None = Query(None, description="Filter by active status"),
    owner_email: str | None = Query(None, max_length=200, description="Search by owner email"),
    # ── Sorting ───────────────────────────────────────────
    sort_by: WebhookSortField = Query(WebhookSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    # ── Pagination ────────────────────────────────────────
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    # ── Auth ──────────────────────────────────────────────
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all agent webhooks with filtering, sorting, and pagination."""

    # Subquery for recent delivery failure count (last 7 days)
    failure_count_sq = (
        select(
            WebhookDelivery.webhook_id,
            func.count(WebhookDelivery.id).label("recent_failures"),
        )
        .where(WebhookDelivery.success.is_(False))
        .group_by(WebhookDelivery.webhook_id)
        .subquery()
    )

    query = (
        select(
            AgentWebhook,
            Agent.name.label("agent_name"),
            User.email.label("owner_email"),
            func.coalesce(failure_count_sq.c.recent_failures, 0).label("recent_failures"),
        )
        .join(Agent, AgentWebhook.agent_id == Agent.id)
        .join(User, AgentWebhook.user_id == User.id)
        .outerjoin(failure_count_sq, AgentWebhook.id == failure_count_sq.c.webhook_id)
    )

    # ── Apply filters ─────────────────────────────────────
    filters = []

    if search:
        pattern = f"%{escape_like(search)}%"
        filters.append(Agent.name.ilike(pattern))

    if is_active is not None:
        filters.append(AgentWebhook.is_active == is_active)

    if owner_email:
        filters.append(User.email.ilike(f"%{escape_like(owner_email)}%"))

    if filters:
        query = query.where(*filters)

    # ── Total count ───────────────────────────────────────
    count_query = select(func.count()).select_from(
        select(AgentWebhook.id)
        .join(Agent, AgentWebhook.agent_id == Agent.id)
        .join(User, AgentWebhook.user_id == User.id)
        .subquery()
    )
    if filters:
        count_query = select(func.count()).select_from(
            select(AgentWebhook.id)
            .join(Agent, AgentWebhook.agent_id == Agent.id)
            .join(User, AgentWebhook.user_id == User.id)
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

    query = query.order_by(order_clause, AgentWebhook.id.desc())

    # ── Offset pagination ─────────────────────────────────
    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit)

    result = await db.execute(query)
    rows = result.all()

    items = [
        AdminWebhookOut(
            id=row.AgentWebhook.id,
            agent_id=row.AgentWebhook.agent_id,
            agent_name=row.agent_name,
            is_active=row.AgentWebhook.is_active,
            total_triggers=row.AgentWebhook.total_triggers,
            last_triggered_at=row.AgentWebhook.last_triggered_at,
            recent_failures=row.recent_failures,
            owner_email=row.owner_email,
            user_id=row.AgentWebhook.user_id,
            created_at=row.AgentWebhook.created_at,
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
