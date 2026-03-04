from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, cast, func, select, Date as SADate, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.agent import Agent
from app.models.run import Run
from app.models.user import User
from app.schemas.analytics import (
    AgentAnalyticsData,
    AnalyticsOverview,
    CostTrendData,
    DailyCostItem,
    DailyErrorItem,
    DailyMetricItem,
    DailyRunItem,
    ErrorCategoryItem,
    ErrorTrendData,
    ModelComparisonData,
    ModelComparisonItem,
    ModelUsageItem,
    RecentErrorItem,
    ScheduledVsManualData,
    StatusCounts,
    TopAgentItem,
    TriggerTypeStats,
)
from app.schemas.responses import (
    AgentAnalyticsResponse,
    AnalyticsResponse,
    CostTrendResponse,
    ErrorTrendResponse,
    ModelComparisonResponse,
    ScheduledVsManualResponse,
)
from app.utils.error_classifier import classify_error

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


def _validated_period(period: int) -> tuple[int, datetime]:
    if period not in ALLOWED_PERIODS:
        period = 30
    return period, datetime.now(timezone.utc) - timedelta(days=period)


def _fill_daily_dates(period: int) -> list[str]:
    today = datetime.now(timezone.utc).date()
    return [str(today - timedelta(days=period - 1 - i)) for i in range(period)]


# ── Error Trends ──────────────────────────────────────────────


@router.get("/error-trends", summary="Error trends over time", response_model=ErrorTrendResponse)
async def get_error_trends(
    period: int = Query(default=30),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    period, since = _validated_period(period)
    filters = _base_filter(current_user.id, since)

    daily_query = (
        select(
            cast(func.date_trunc("day", Run.created_at), SADate).label("day"),
            func.count().label("total_count"),
            func.count(case((Run.status.in_(["error", "timeout"]), 1))).label("error_count"),
        )
        .where(*filters)
        .group_by(text("1"))
        .order_by(text("1"))
    )

    error_runs_query = (
        select(Run.error_message)
        .where(*filters, Run.status.in_(["error", "timeout"]))
    )

    daily_rows = (await db.execute(daily_query)).all()
    error_rows = (await db.execute(error_runs_query)).all()

    daily_map = {str(r.day): (r.error_count, r.total_count) for r in daily_rows}
    daily = []
    for d in _fill_daily_dates(period):
        err, total = daily_map.get(d, (0, 0))
        daily.append(DailyErrorItem(
            date=d, error_count=err, total_count=total,
            error_rate=round(err / total, 4) if total else 0.0,
        ))

    cat_counts: dict[str, int] = {}
    for row in error_rows:
        cat = classify_error(row.error_message)
        cat_counts[cat] = cat_counts.get(cat, 0) + 1

    return {"status": "success", "data": ErrorTrendData(
        period_days=period,
        daily=daily,
        categories=sorted(
            [ErrorCategoryItem(category=k, count=v) for k, v in cat_counts.items()],
            key=lambda x: x.count, reverse=True,
        ),
    )}


# ── Cost Trends ───────────────────────────────────────────────


@router.get("/cost-trends", summary="Cost and token trends over time", response_model=CostTrendResponse)
async def get_cost_trends(
    period: int = Query(default=30),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    period, since = _validated_period(period)
    filters = _base_filter(current_user.id, since)

    daily_query = (
        select(
            cast(func.date_trunc("day", Run.created_at), SADate).label("day"),
            func.coalesce(func.sum(Run.total_cost), 0.0).label("total_cost"),
            func.coalesce(func.sum(Run.total_tokens), 0).label("total_tokens"),
            func.count().label("run_count"),
        )
        .where(*filters)
        .group_by(text("1"))
        .order_by(text("1"))
    )

    daily_rows = (await db.execute(daily_query)).all()
    daily_map = {str(r.day): r for r in daily_rows}

    daily = []
    sum_cost = 0.0
    sum_tokens = 0
    sum_runs = 0
    for d in _fill_daily_dates(period):
        r = daily_map.get(d)
        cost = float(r.total_cost) if r else 0.0
        tokens = int(r.total_tokens) if r else 0
        runs = r.run_count if r else 0
        sum_cost += cost
        sum_tokens += tokens
        sum_runs += runs
        daily.append(DailyCostItem(date=d, total_cost=round(cost, 6), total_tokens=tokens, run_count=runs))

    return {"status": "success", "data": CostTrendData(
        period_days=period,
        daily=daily,
        total_cost=round(sum_cost, 6),
        total_tokens=sum_tokens,
        avg_cost_per_run=round(sum_cost / sum_runs, 6) if sum_runs else 0.0,
    )}


# ── Model Comparison ─────────────────────────────────────────


@router.get("/model-comparison", summary="Compare performance across models", response_model=ModelComparisonResponse)
async def get_model_comparison(
    period: int = Query(default=30),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    period, since = _validated_period(period)
    filters = _base_filter(current_user.id, since)

    query = (
        select(
            func.coalesce(Run.model_used, "unknown").label("model"),
            func.count().label("run_count"),
            func.coalesce(func.avg(case((Run.status == "success", 1.0), else_=0.0)), 0.0).label("success_rate"),
            func.avg(Run.duration_ms).label("avg_duration_ms"),
            func.coalesce(func.avg(Run.total_tokens), 0.0).label("avg_tokens"),
            func.coalesce(func.avg(Run.total_cost), 0.0).label("avg_cost"),
            func.coalesce(func.sum(Run.total_cost), 0.0).label("total_cost"),
        )
        .where(*filters, Run.model_used.isnot(None))
        .group_by(Run.model_used)
        .order_by(func.count().desc())
    )

    rows = (await db.execute(query)).all()

    return {"status": "success", "data": ModelComparisonData(
        period_days=period,
        models=[
            ModelComparisonItem(
                model=r.model,
                run_count=r.run_count,
                success_rate=round(float(r.success_rate), 4),
                avg_duration_ms=round(float(r.avg_duration_ms)) if r.avg_duration_ms else None,
                avg_tokens=round(float(r.avg_tokens), 1),
                avg_cost=round(float(r.avg_cost), 6),
                total_cost=round(float(r.total_cost), 6),
            )
            for r in rows
        ],
    )}


# ── Agent Analytics ──────────────────────────────────────────


@router.get("/agents/{agent_id}", summary="Detailed analytics for a specific agent", response_model=AgentAnalyticsResponse)
async def get_agent_analytics(
    agent_id: str,
    period: int = Query(default=30),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Verify agent ownership
    agent_check = await db.execute(
        select(Agent.id).where(Agent.id == agent_id, Agent.user_id == current_user.id)
    )
    if not agent_check.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Agent not found"},
        )

    period, since = _validated_period(period)
    filters = [Run.agent_id == agent_id, Run.user_id == current_user.id, Run.created_at >= since]

    # Aggregates
    agg_query = select(
        func.count().label("total_runs"),
        func.coalesce(func.avg(case((Run.status == "success", 1.0), else_=0.0)), 0.0).label("success_rate"),
        func.avg(Run.duration_ms).label("avg_duration_ms"),
        func.coalesce(func.sum(Run.total_cost), 0.0).label("total_cost"),
    ).where(*filters)

    # Daily runs
    daily_runs_query = (
        select(
            cast(func.date_trunc("day", Run.created_at), SADate).label("day"),
            func.count().label("run_count"),
        )
        .where(*filters)
        .group_by(text("1")).order_by(text("1"))
    )

    # Daily success rate
    daily_sr_query = (
        select(
            cast(func.date_trunc("day", Run.created_at), SADate).label("day"),
            func.coalesce(func.avg(case((Run.status == "success", 1.0), else_=0.0)), 0.0).label("sr"),
        )
        .where(*filters)
        .group_by(text("1")).order_by(text("1"))
    )

    # Daily cost
    daily_cost_query = (
        select(
            cast(func.date_trunc("day", Run.created_at), SADate).label("day"),
            func.coalesce(func.sum(Run.total_cost), 0.0).label("cost"),
        )
        .where(*filters)
        .group_by(text("1")).order_by(text("1"))
    )

    # Recent errors
    errors_query = (
        select(Run.id, Run.error_message, Run.created_at)
        .where(*filters, Run.status.in_(["error", "timeout"]))
        .order_by(Run.created_at.desc())
        .limit(10)
    )

    # Model usage
    model_query = (
        select(
            func.coalesce(Run.model_used, "unknown").label("model"),
            func.count().label("run_count"),
        )
        .where(*filters, Run.model_used.isnot(None))
        .group_by(Run.model_used)
        .order_by(func.count().desc())
    )

    agg = (await db.execute(agg_query)).one()
    dr_rows = (await db.execute(daily_runs_query)).all()
    dsr_rows = (await db.execute(daily_sr_query)).all()
    dc_rows = (await db.execute(daily_cost_query)).all()
    err_rows = (await db.execute(errors_query)).all()
    model_rows = (await db.execute(model_query)).all()

    dates = _fill_daily_dates(period)
    dr_map = {str(r.day): r.run_count for r in dr_rows}
    dsr_map = {str(r.day): float(r.sr) for r in dsr_rows}
    dc_map = {str(r.day): float(r.cost) for r in dc_rows}

    return {"status": "success", "data": AgentAnalyticsData(
        period_days=period,
        total_runs=agg.total_runs,
        success_rate=round(float(agg.success_rate), 4),
        avg_duration_ms=round(float(agg.avg_duration_ms)) if agg.avg_duration_ms else None,
        total_cost=round(float(agg.total_cost), 6),
        daily_runs=[DailyRunItem(date=d, run_count=dr_map.get(d, 0)) for d in dates],
        daily_success_rate=[DailyMetricItem(date=d, value=round(dsr_map.get(d, 0.0), 4)) for d in dates],
        daily_cost=[DailyMetricItem(date=d, value=round(dc_map.get(d, 0.0), 6)) for d in dates],
        recent_errors=[
            RecentErrorItem(
                run_id=r.id,
                error_message=r.error_message or "",
                error_category=classify_error(r.error_message),
                created_at=r.created_at.isoformat() if r.created_at else "",
            )
            for r in err_rows
        ],
        model_usage=[ModelUsageItem(model=r.model, run_count=r.run_count) for r in model_rows],
    )}


# ── Scheduled vs Manual ─────────────────────────────────────


@router.get("/scheduled-vs-manual", summary="Compare scheduled vs manual runs", response_model=ScheduledVsManualResponse)
async def get_scheduled_vs_manual(
    period: int = Query(default=30),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    period, since = _validated_period(period)
    filters = _base_filter(current_user.id, since)

    def _trigger_stats(is_scheduled: bool):
        condition = Run.schedule_id.isnot(None) if is_scheduled else Run.schedule_id.is_(None)
        return select(
            func.count().label("run_count"),
            func.coalesce(func.avg(case((Run.status == "success", 1.0), else_=0.0)), 0.0).label("success_rate"),
            func.avg(Run.duration_ms).label("avg_duration_ms"),
            func.coalesce(func.sum(Run.total_cost), 0.0).label("total_cost"),
        ).where(*filters, condition)

    sched = (await db.execute(_trigger_stats(True))).one()
    manual = (await db.execute(_trigger_stats(False))).one()

    def _to_stats(r) -> TriggerTypeStats:
        return TriggerTypeStats(
            run_count=r.run_count,
            success_rate=round(float(r.success_rate), 4),
            avg_duration_ms=round(float(r.avg_duration_ms)) if r.avg_duration_ms else None,
            total_cost=round(float(r.total_cost), 6),
        )

    return {"status": "success", "data": ScheduledVsManualData(
        period_days=period,
        scheduled=_to_stats(sched),
        manual=_to_stats(manual),
    )}
