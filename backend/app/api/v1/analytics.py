from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, cast, func, select, Date as SADate, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.agent import Agent
from app.models.run import Run
from app.models.user import User
from app.schemas.analytics import (
    AnalyticsOverview,
    DailyRunItem,
    ModelUsageItem,
    StatusCounts,
    TopAgentItem,
)
from app.schemas.responses import AnalyticsResponse

router = APIRouter()

ALLOWED_PERIODS = {7, 30, 90}


def _base_filter(user_id: str, since: datetime):
    """Common WHERE clause for all analytics queries."""
    return [Run.user_id == user_id, Run.created_at >= since]


@router.get("/overview", summary="Get analytics overview for a time period", response_model=AnalyticsResponse)
async def get_analytics_overview(
    period: int = Query(default=30),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if period not in ALLOWED_PERIODS:
        period = 30
    since = datetime.now(timezone.utc) - timedelta(days=period)
    user_id = current_user.id
    filters = _base_filter(user_id, since)

    # Build all 4 queries upfront — execute sequentially on same session
    # (SQLAlchemy async session is not safe for concurrent use)
    agg_query = select(
        func.count().label("total_runs"),
        func.count(case((Run.status == "success", 1))).label("success"),
        func.count(case((Run.status == "error", 1))).label("error"),
        func.count(case((Run.status == "timeout", 1))).label("timeout"),
        func.count(case((Run.status == "pending", 1))).label("pending"),
        func.count(case((Run.status == "running", 1))).label("running"),
        func.coalesce(func.sum(Run.total_tokens), 0).label("total_tokens"),
        func.coalesce(func.sum(Run.total_cost), 0.0).label("total_cost"),
        func.coalesce(func.sum(Run.credits_used), 0).label("total_credits_used"),
        func.avg(Run.duration_ms).label("avg_duration_ms"),
        # Embed model usage as sub-aggregates to reduce round-trips
    ).where(*filters)

    model_query = (
        select(
            func.coalesce(Run.model_used, "unknown").label("model"),
            func.count().label("run_count"),
        )
        .where(*filters)
        .where(Run.model_used.isnot(None))
        .group_by(Run.model_used)
        .order_by(func.count().desc())
    )

    daily_query = (
        select(
            cast(func.date_trunc("day", Run.created_at), SADate).label("day"),
            func.count().label("run_count"),
        )
        .where(*filters)
        .group_by(text("1"))
        .order_by(text("1"))
    )

    agents_query = (
        select(
            Run.agent_id,
            Agent.name.label("agent_name"),
            func.count().label("run_count"),
            func.coalesce(
                func.avg(case((Run.status == "success", 1.0), else_=0.0)),
                0.0,
            ).label("success_rate"),
        )
        .join(Agent, Run.agent_id == Agent.id)
        .where(*filters, Agent.is_active == True)  # noqa: E712
        .group_by(Run.agent_id, Agent.name)
        .order_by(func.count().desc())
        .limit(5)
    )

    # Execute all queries — sequential but minimal overhead (same connection)
    agg = (await db.execute(agg_query)).one()
    model_rows = (await db.execute(model_query)).all()
    daily_rows = (await db.execute(daily_query)).all()
    agents_rows = (await db.execute(agents_query)).all()

    # Fill missing days with 0
    daily_map = {str(row.day): row.run_count for row in daily_rows}
    today = datetime.now(timezone.utc).date()
    daily_runs = [
        DailyRunItem(
            date=str(today - timedelta(days=period - 1 - i)),
            run_count=daily_map.get(str(today - timedelta(days=period - 1 - i)), 0),
        )
        for i in range(period)
    ]

    overview = AnalyticsOverview(
        period_days=period,
        total_runs=agg.total_runs,
        status_counts=StatusCounts(
            success=agg.success,
            error=agg.error,
            timeout=agg.timeout,
            pending=agg.pending,
            running=agg.running,
        ),
        total_tokens=int(agg.total_tokens),
        total_cost=float(agg.total_cost),
        total_credits_used=int(agg.total_credits_used),
        avg_duration_ms=float(agg.avg_duration_ms) if agg.avg_duration_ms else None,
        model_usage=[
            ModelUsageItem(model=row.model, run_count=row.run_count)
            for row in model_rows
        ],
        daily_runs=daily_runs,
        top_agents=[
            TopAgentItem(
                agent_id=row.agent_id,
                agent_name=row.agent_name or "Deleted Agent",
                run_count=row.run_count,
                success_rate=round(float(row.success_rate), 4),
            )
            for row in agents_rows
        ],
    )

    return {"status": "success", "data": overview}
