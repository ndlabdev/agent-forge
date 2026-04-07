"""Admin A/B test management endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.ab_test import ABTest, ABTestVariant
from app.models.agent import Agent
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.utils.admin_pagination import paginated_list, paginated_response
from app.schemas.admin import (
    AdminABTestOut,
    AdminABTestDetail,
    AdminABTestVariantOut,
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
    search: str | None = Query(None, max_length=200, description="Search by agent name"),
    status_filter: str | None = Query(None, alias="status", max_length=50, description="Filter by status"),
    owner_email: str | None = Query(None, max_length=200, description="Search by owner email"),
    sort_by: ABTestSortField = Query(ABTestSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List all A/B tests with filtering, sorting, and pagination."""
    data_query = (
        select(ABTest, Agent.name.label("agent_name"), User.email.label("owner_email"))
        .join(Agent, ABTest.agent_id == Agent.id)
        .join(User, ABTest.user_id == User.id)
    )
    count_base = (
        select(ABTest.id)
        .join(Agent, ABTest.agent_id == Agent.id)
        .join(User, ABTest.user_id == User.id)
    )

    filters: list = []
    if search:
        filters.append(Agent.name.ilike(f"%{escape_like(search)}%"))
    if status_filter:
        filters.append(ABTest.status == status_filter)
    if owner_email:
        filters.append(User.email.ilike(f"%{escape_like(owner_email)}%"))

    rows, total = await paginated_list(
        db,
        data_query=data_query,
        count_base=count_base,
        filters=filters,
        sort_column=SORT_FIELD_MAP[sort_by],
        sort_order=sort_order,
        tiebreaker=ABTest.id,
        page=page,
        limit=limit,
    )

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

    return paginated_response(items, page=page, limit=limit, total=total)


@router.get("/{test_id}")
async def get_ab_test(
    test_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(ABTest, Agent.name.label("agent_name"), User.email.label("owner_email"))
        .join(Agent, ABTest.agent_id == Agent.id)
        .join(User, ABTest.user_id == User.id)
        .where(ABTest.id == test_id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AB_TEST_NOT_FOUND", "message": "A/B test not found"},
        )

    variant_result = await db.execute(
        select(ABTestVariant)
        .where(ABTestVariant.test_id == test_id)
        .order_by(ABTestVariant.variant_order)
    )
    variants = [
        AdminABTestVariantOut(
            id=v.id, name=v.name, system_prompt=v.system_prompt, model=v.model,
            avg_cost=v.avg_cost, avg_duration_ms=v.avg_duration_ms,
            success_rate=v.success_rate, total_runs=v.total_runs,
        )
        for v in variant_result.scalars()
    ]

    test = row.ABTest
    return {
        "status": "success",
        "data": AdminABTestDetail(
            id=test.id, agent_id=test.agent_id, agent_name=row.agent_name,
            name=test.name, status=test.status, variant_count=test.variant_count,
            total_runs=test.total_runs, completed_runs=test.completed_runs,
            owner_email=row.owner_email, user_id=test.user_id,
            created_at=test.created_at, description=test.description,
            task_count=test.task_count, error_message=test.error_message,
            started_at=test.started_at, completed_at=test.completed_at,
            updated_at=test.updated_at, variants=variants,
        ),
    }
