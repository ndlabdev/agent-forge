"""Admin alert rule management endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.agent import Agent
from app.models.alert_rule import AlertRule
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.utils.admin_pagination import paginated_list, paginated_response
from app.schemas.admin import (
    AdminAlertRuleOut,
    AdminAlertRuleDetail,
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
    search: str | None = Query(None, max_length=200, description="Search by name"),
    is_active: bool | None = Query(None, description="Filter by active status"),
    owner_email: str | None = Query(None, max_length=200, description="Search by owner email"),
    metric: str | None = Query(None, max_length=100, description="Filter by metric type"),
    sort_by: AlertRuleSortField = Query(AlertRuleSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List all alert rules with filtering, sorting, and pagination."""
    data_query = (
        select(AlertRule, User.email.label("owner_email"))
        .join(User, AlertRule.user_id == User.id)
    )
    count_base = (
        select(AlertRule.id)
        .join(User, AlertRule.user_id == User.id)
    )

    filters: list = []
    if search:
        filters.append(AlertRule.name.ilike(f"%{escape_like(search)}%"))
    if is_active is not None:
        filters.append(AlertRule.is_active == is_active)
    if owner_email:
        filters.append(User.email.ilike(f"%{escape_like(owner_email)}%"))
    if metric:
        filters.append(AlertRule.metric == metric)

    rows, total = await paginated_list(
        db,
        data_query=data_query,
        count_base=count_base,
        filters=filters,
        sort_column=SORT_FIELD_MAP[sort_by],
        sort_order=sort_order,
        tiebreaker=AlertRule.id,
        page=page,
        limit=limit,
    )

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

    return paginated_response(items, page=page, limit=limit, total=total)


@router.get("/{rule_id}")
async def get_alert_rule(
    rule_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(
            AlertRule,
            User.email.label("owner_email"),
            Agent.name.label("agent_name"),
        )
        .join(User, AlertRule.user_id == User.id)
        .outerjoin(Agent, AlertRule.agent_id == Agent.id)
        .where(AlertRule.id == rule_id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ALERT_RULE_NOT_FOUND", "message": "Alert rule not found"},
        )

    rule = row.AlertRule
    return {
        "status": "success",
        "data": AdminAlertRuleDetail(
            id=rule.id, name=rule.name, metric=rule.metric,
            operator=rule.operator, threshold=rule.threshold,
            window_minutes=rule.window_minutes, is_active=rule.is_active,
            last_triggered_at=rule.last_triggered_at,
            owner_email=row.owner_email, user_id=rule.user_id,
            created_at=rule.created_at, agent_id=rule.agent_id,
            agent_name=row.agent_name, cooldown_minutes=rule.cooldown_minutes,
            channel_in_app=rule.channel_in_app, channel_email=rule.channel_email,
            updated_at=rule.updated_at,
        ),
    }
