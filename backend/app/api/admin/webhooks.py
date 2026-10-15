"""Admin webhook management endpoints."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.agent import Agent
from app.models.agent_webhook import AgentWebhook
from app.models.webhook_delivery import WebhookDelivery
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.utils.admin_pagination import paginated_list, paginated_response
from app.schemas.admin import (
    AdminWebhookDetail,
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
    search: str | None = Query(None, max_length=200, description="Search by agent name"),
    is_active: bool | None = Query(None, description="Filter by active status"),
    owner_email: str | None = Query(None, max_length=200, description="Search by owner email"),
    sort_by: WebhookSortField = Query(WebhookSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List all agent webhooks with filtering, sorting, and pagination."""
    # Subquery for delivery failures in the last 7 days
    seven_days_ago = datetime.now(timezone.utc) - timedelta(days=7)
    failure_count_sq = (
        select(
            WebhookDelivery.webhook_id,
            func.count(WebhookDelivery.id).label("recent_failures"),
        )
        .where(
            # Failed for good — not deliveries still on their way (pending, retrying).
            WebhookDelivery.state == "failed",
            WebhookDelivery.created_at >= seven_days_ago,
        )
        .group_by(WebhookDelivery.webhook_id)
        .subquery()
    )

    data_query = (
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
    count_base = (
        select(AgentWebhook.id)
        .join(Agent, AgentWebhook.agent_id == Agent.id)
        .join(User, AgentWebhook.user_id == User.id)
    )

    filters: list = []
    if search:
        filters.append(Agent.name.ilike(f"%{escape_like(search)}%"))
    if is_active is not None:
        filters.append(AgentWebhook.is_active == is_active)
    if owner_email:
        filters.append(User.email.ilike(f"%{escape_like(owner_email)}%"))

    rows, total = await paginated_list(
        db,
        data_query=data_query,
        count_base=count_base,
        filters=filters,
        sort_column=SORT_FIELD_MAP[sort_by],
        sort_order=sort_order,
        tiebreaker=AgentWebhook.id,
        page=page,
        limit=limit,
    )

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

    return paginated_response(items, page=page, limit=limit, total=total)


@router.get("/{webhook_id}")
async def get_webhook(
    webhook_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    seven_days_ago = datetime.now(timezone.utc) - timedelta(days=7)
    failure_count_sq = (
        select(
            WebhookDelivery.webhook_id,
            func.count(WebhookDelivery.id).label("recent_failures"),
        )
        .where(
            WebhookDelivery.success.is_(False),
            WebhookDelivery.created_at >= seven_days_ago,
        )
        .group_by(WebhookDelivery.webhook_id)
        .subquery()
    )

    result = await db.execute(
        select(
            AgentWebhook,
            Agent.name.label("agent_name"),
            User.email.label("owner_email"),
            func.coalesce(failure_count_sq.c.recent_failures, 0).label("recent_failures"),
        )
        .join(Agent, AgentWebhook.agent_id == Agent.id)
        .join(User, AgentWebhook.user_id == User.id)
        .outerjoin(failure_count_sq, AgentWebhook.id == failure_count_sq.c.webhook_id)
        .where(AgentWebhook.id == webhook_id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WEBHOOK_NOT_FOUND", "message": "Webhook not found"},
        )

    webhook = row.AgentWebhook
    return {
        "status": "success",
        "data": AdminWebhookDetail(
            id=webhook.id, agent_id=webhook.agent_id, agent_name=row.agent_name,
            is_active=webhook.is_active, total_triggers=webhook.total_triggers,
            last_triggered_at=webhook.last_triggered_at,
            recent_failures=row.recent_failures,
            owner_email=row.owner_email, user_id=webhook.user_id,
            created_at=webhook.created_at, callback_url=webhook.callback_url,
            callback_secret_hint=webhook.callback_secret_hint,
            events=webhook.events or [], last_callback_at=webhook.last_callback_at,
            updated_at=webhook.updated_at,
        ),
    }
