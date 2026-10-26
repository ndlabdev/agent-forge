from datetime import datetime, timedelta, timezone

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import case, cast, func, or_, select, Date as SADate, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_scope, get_owned_agent
from app.core.agent_access import Access
from app.core.database import get_db
from app.core.rate_limit import export_rate_limit
from app.models.agent import Agent
from app.models.run import Run, RunStatus
from app.models.user import User
from app.schemas.analytics import (
    AgentAnalyticsData,
    AnalyticsOverview,
    CostTrendData,
    DailyCostItem,
    DailyErrorItem,
    DailyMetricItem,
    DailyOutcomeItem,
    DailyRunItem,
    DailySuccessItem,
    ErrorCategoryItem,
    ErrorTrendData,
    ModelComparisonData,
    ModelComparisonItem,
    ModelUsageItem,
    PreviousPeriodComparison,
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
from app.core.run_reasons import reason_of

router = APIRouter()

ALLOWED_PERIODS = {7, 30, 90}


def _parse_date_range(
    period: int,
    start_date: str | None,
    end_date: str | None,
) -> tuple[int, datetime, datetime]:
    """Return (period_days, since, until) from either preset period or custom range."""
    now = datetime.now(timezone.utc)
    if start_date and end_date:
        try:
            since = datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            until = datetime.strptime(end_date, "%Y-%m-%d").replace(
                hour=23, minute=59, second=59, tzinfo=timezone.utc
            )
            days = max((until - since).days + 1, 1)
            return days, since, until
        except ValueError:
            pass
    if period not in ALLOWED_PERIODS:
        period = 30
    return period, now - timedelta(days=period), now


def _base_filter(user_id: str, since: datetime, until: datetime | None = None):
    """Common WHERE clause for all analytics queries."""
    filters = [Run.user_id == user_id, Run.created_at >= since]
    if until:
        filters.append(Run.created_at <= until)
    return filters


@router.get("/overview", summary="Get analytics overview for a time period", response_model=AnalyticsResponse)
async def get_analytics_overview(
    period: int = Query(default=30),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    period, since, until = _parse_date_range(period, start_date, end_date)
    user_id = current_user.id

    # Cache 60s — see PRODUCTION_AUDIT DB-4. Dashboards reload often, but the
    # 5-query aggregate is expensive. Refresh on the minute is acceptable UX.
    from app.core.response_cache import cache_get, cache_set
    # By the day (a key with the time to the second never hit twice).
    cache_key = f"analytics:overview:{user_id}:{period}:{since.date()}:{until.date() if until else 'now'}"
    cached = await cache_get(cache_key)
    if cached is not None:
        return cached

    filters = _base_filter(user_id, since, until)

    # Build all 4 queries upfront — execute sequentially on same session
    # (SQLAlchemy async session is not safe for concurrent use)
    agg_query = select(
        func.count().label("total_runs"),
        func.count(case((Run.status == RunStatus.SUCCESS, 1))).label("success"),
        func.count(case((Run.status == RunStatus.ERROR, 1))).label("error"),
        func.count(case((Run.status == RunStatus.TIMEOUT, 1))).label("timeout"),
        func.count(case((Run.status == RunStatus.PENDING, 1))).label("pending"),
        func.count(case((Run.status == RunStatus.RUNNING, 1))).label("running"),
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
                func.avg(case((Run.status == RunStatus.SUCCESS, 1.0), else_=0.0)),
                0.0,
            ).label("success_rate"),
        )
        .join(Agent, Run.agent_id == Agent.id)
        .where(*filters, Agent.is_active == True)  # noqa: E712
        .group_by(Run.agent_id, Agent.name)
        .order_by(func.count().desc())
        .limit(5)
    )

    # Previous period comparison query
    prev_since = since - timedelta(days=period)
    prev_filters = _base_filter(user_id, prev_since, since)
    prev_query = select(
        func.count().label("total_runs"),
        func.coalesce(func.sum(Run.total_tokens), 0).label("total_tokens"),
        func.coalesce(func.sum(Run.total_cost), 0.0).label("total_cost"),
        func.coalesce(func.sum(Run.credits_used), 0).label("total_credits_used"),
        func.count(case((Run.status == RunStatus.SUCCESS, 1))).label("success"),
    ).where(*prev_filters)

    # Execute all queries — sequential but minimal overhead (same connection)
    agg = (await db.execute(agg_query)).one()
    model_rows = (await db.execute(model_query)).all()
    daily_rows = (await db.execute(daily_query)).all()
    agents_rows = (await db.execute(agents_query)).all()
    prev_agg = (await db.execute(prev_query)).one()

    # Fill missing days with 0
    daily_map = {str(row.day): row.run_count for row in daily_rows}
    daily_runs = [
        DailyRunItem(date=d, run_count=daily_map.get(d, 0))
        for d in _fill_daily_dates(period, since)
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
        previous=PreviousPeriodComparison(
            total_runs=prev_agg.total_runs,
            total_tokens=int(prev_agg.total_tokens),
            total_cost=float(prev_agg.total_cost),
            total_credits_used=int(prev_agg.total_credits_used),
            success_count=prev_agg.success,
        ),
    )

    # Cache the JSON-serializable form so Redis stores plain dicts; response
    # model conversion still runs on cache hits.
    payload = {"status": "success", "data": overview.model_dump()}
    await cache_set(cache_key, payload, ttl_seconds=60)
    return payload


def _validated_period(
    period: int,
    start_date: str | None = None,
    end_date: str | None = None,
) -> tuple[int, datetime, datetime]:
    return _parse_date_range(period, start_date, end_date)


def _fill_daily_dates(period: int, since: datetime | None = None) -> list[str]:
    if since:
        start = since.date()
        return [str(start + timedelta(days=i)) for i in range(period)]
    today = datetime.now(timezone.utc).date()
    return [str(today - timedelta(days=period - 1 - i)) for i in range(period)]


# ── Error Trends ──────────────────────────────────────────────


@router.get("/error-trends", summary="Error trends over time", response_model=ErrorTrendResponse)
async def get_error_trends(
    period: int = Query(default=30),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    period, since, until = _validated_period(period, start_date, end_date)
    filters = _base_filter(current_user.id, since, until)

    daily_query = (
        select(
            cast(func.date_trunc("day", Run.created_at), SADate).label("day"),
            func.count().label("total_count"),
            # Errors and time-outs: a cancelled run isn't one.
            func.count(case((Run.status.in_((RunStatus.ERROR, RunStatus.TIMEOUT)), 1))).label("error_count"),
        )
        .where(*filters)
        .group_by(text("1"))
        .order_by(text("1"))
    )

    # Why they failed (core/run_reasons), counted in SQL — not every message fetched.
    from app.core.run_reasons import reason_sql
    reason = reason_sql().label("reason")
    reasons_query = (
        select(reason, func.count().label("n"))
        .where(*filters, Run.status.in_((RunStatus.ERROR, RunStatus.TIMEOUT)))
        .group_by(text("1"))
    )

    daily_rows = (await db.execute(daily_query)).all()
    reason_rows = (await db.execute(reasons_query)).all()

    daily_map = {str(r.day): (r.error_count, r.total_count) for r in daily_rows}
    daily = []
    for d in _fill_daily_dates(period, since):
        err, total = daily_map.get(d, (0, 0))
        daily.append(DailyErrorItem(
            date=d, error_count=err, total_count=total,
            error_rate=round(err / total, 4) if total else 0.0,
        ))

    cat_counts = {row.reason: row.n for row in reason_rows}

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
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    period, since, until = _validated_period(period, start_date, end_date)
    filters = _base_filter(current_user.id, since, until)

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
    for d in _fill_daily_dates(period, since):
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
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    period, since, until = _validated_period(period, start_date, end_date)
    filters = _base_filter(current_user.id, since, until)

    query = (
        select(
            func.coalesce(Run.model_used, "unknown").label("model"),
            func.count().label("run_count"),
            func.coalesce(func.avg(case((Run.status == RunStatus.SUCCESS, 1.0), else_=0.0)), 0.0).label("success_rate"),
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


# ── The Analytics page (docs/ANALYTICS_PLAN.md §6) ──────────


@router.get("/report", summary="Runs, failures, credits and time for a period — by day, agent, source, model and reason")
async def get_report(
    period: int | None = Query(default=30, description="7, 30 or 90 days to today"),
    start: str | None = Query(default=None, max_length=10, description="YYYY-MM-DD (with end)"),
    end: str | None = Query(default=None, max_length=10, description="YYYY-MM-DD, included"),
    agent_id: str | None = Query(default=None, max_length=64),
    source: str | None = Query(default=None, max_length=20),
    current_user: User = Depends(require_scope("usage:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    from app.core import analytics, key_scope
    from app.core.dashboard import space_of
    # A key that reaches only some agents reports on one of them, not the whole space.
    limited = key_scope.current()
    if limited is not None and limited.agent_ids is not None and agent_id not in limited.agent_ids:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "KEY_LIMITED_TO_AGENTS", "message": "This key reaches only some agents: pass one of them as agent_id"})
    try:
        win = analytics.window_of(period, start, end)
    except analytics.BadRange as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {"code": "INVALID_RANGE", "message": str(exc)}) from exc
    if source and source not in analytics.SOURCES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            {"code": "INVALID_SOURCE", "message": f"The source is one of {', '.join(analytics.SOURCES)}"})
    space = await space_of(db, current_user)
    return {"status": "success", "data": await analytics.report(db, current_user.id, space, win, agent_id, source)}


# ── Agent Analytics ──────────────────────────────────────────


@router.get("/agents/{agent_id}", summary="Detailed analytics for a specific agent", response_model=AgentAnalyticsResponse)
async def get_agent_analytics(
    agent_id: str,
    period: int = Query(default=30),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Everyone's runs for those who manage it; otherwise your own (core/agent_access).
    agent = await get_owned_agent(agent_id, current_user.id, db, need=Access.USE)
    from app.core.agent_access import access_to
    everyone = await access_to(db, current_user.id, agent) >= Access.MANAGE

    period, since, _until = _validated_period(period)
    base = [Run.agent_id == agent_id, Run.created_at >= since]
    if not everyone:
        base.append(Run.user_id == current_user.id)
    # Its own runs, as its Overview counts them; evals and runs as a step of
    # another agent are counted apart (docs/AGENTS_UI_PLAN.md §9, Q8).
    filters = [*base, Run.parent_run_id.is_(None), Run.origin.is_distinct_from("eval")]
    failed_statuses = (RunStatus.ERROR, RunStatus.TIMEOUT)
    is_ok = Run.status == RunStatus.SUCCESS
    is_failed = Run.status.in_(failed_statuses)
    finished = Run.status.in_((RunStatus.SUCCESS, *failed_statuses))

    agg_query = select(
        func.count().label("total_runs"),
        func.count().filter(is_ok).label("succeeded"),
        func.count().filter(is_failed).label("failed"),
        func.avg(Run.duration_ms).filter(finished).label("avg_ms"),
        func.percentile_cont(0.5).within_group(Run.duration_ms).filter(finished).label("p50_ms"),
        func.percentile_cont(0.95).within_group(Run.duration_ms).filter(finished).label("p95_ms"),
        func.coalesce(func.sum(Run.total_cost), 0.0).label("total_cost"),
    ).where(*filters)
    apart_query = select(
        func.count().filter(Run.origin == "eval").label("evals"),
        func.count().filter(Run.parent_run_id.is_not(None), Run.origin.is_distinct_from("eval")).label("steps"),
    ).where(*base, or_(Run.origin == "eval", Run.parent_run_id.is_not(None)))

    daily_query = (
        select(
            cast(func.date_trunc("day", Run.created_at), SADate).label("day"),
            func.count().label("run_count"),
            func.count().filter(is_ok).label("ok"),
            func.count().filter(is_failed).label("bad"),
            func.coalesce(func.sum(Run.total_cost), 0.0).label("cost"),
        )
        .where(*filters)
        .group_by(text("1")).order_by(text("1"))
    )

    # Errors and time-outs — a cancelled run isn't one.
    errors_query = (
        select(Run.id, Run.status, Run.error_message, Run.created_at)
        .where(*filters, is_failed)
        .order_by(Run.created_at.desc())
        .limit(10)
    )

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
    apart = (await db.execute(apart_query)).one()
    daily_rows = {str(r.day): r for r in (await db.execute(daily_query)).all()}
    err_rows = (await db.execute(errors_query)).all()
    model_rows = (await db.execute(model_query)).all()

    def ms(v) -> float | None:
        return round(float(v)) if v is not None else None

    daily: list[DailyOutcomeItem] = []
    for d in _fill_daily_dates(period):
        r = daily_rows.get(d)
        daily.append(DailyOutcomeItem(
            date=d, succeeded=r.ok if r else 0, failed=r.bad if r else 0,
            other=(r.run_count - r.ok - r.bad) if r else 0, cost=round(float(r.cost), 6) if r else 0.0))
    done = agg.succeeded + agg.failed

    return {"status": "success", "data": AgentAnalyticsData(
        period_days=period,
        scope="everyone" if everyone else "yours",
        total_runs=agg.total_runs,
        succeeded=agg.succeeded,
        failed=agg.failed,
        success_rate=round(agg.succeeded / done, 4) if done else None,
        avg_duration_ms=ms(agg.avg_ms),
        median_duration_ms=ms(agg.p50_ms),
        p95_duration_ms=ms(agg.p95_ms),
        total_cost=round(float(agg.total_cost), 6),
        eval_runs=apart.evals,
        step_runs=apart.steps,
        daily=daily,
        daily_runs=[DailyRunItem(date=x.date, run_count=x.succeeded + x.failed + x.other) for x in daily],
        daily_success_rate=[
            DailySuccessItem(date=x.date, value=round(x.succeeded / (x.succeeded + x.failed), 4)
                             if x.succeeded + x.failed else None)
            for x in daily],
        daily_cost=[DailyMetricItem(date=x.date, value=x.cost) for x in daily],
        recent_errors=[
            RecentErrorItem(
                run_id=r.id,
                error_message=r.error_message or "",
                error_category=reason_of(r.status, r.error_message) or "other",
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
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    period, since, until = _validated_period(period, start_date, end_date)
    filters = _base_filter(current_user.id, since, until)

    def _trigger_stats(is_scheduled: bool):
        condition = Run.schedule_id.isnot(None) if is_scheduled else Run.schedule_id.is_(None)
        return select(
            func.count().label("run_count"),
            func.coalesce(func.avg(case((Run.status == RunStatus.SUCCESS, 1.0), else_=0.0)), 0.0).label("success_rate"),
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


# ── Export ───────────────────────────────────────────────────
# Cap the row-level export so a wide date range can't generate an unbounded file.
_EXPORT_RUNS_MAX = 10_000


@router.get("/export", summary="Export analytics as CSV")
async def export_analytics(
    report: Literal["summary", "cost_by_agent", "runs"] = Query("cost_by_agent"),
    format: Literal["csv"] = Query("csv"),
    period: int = Query(30),
    start_date: str | None = Query(None),
    end_date: str | None = Query(None),
    agent_id: str | None = Query(None, max_length=64),
    source: str | None = Query(None, max_length=20),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(export_rate_limit),
) -> Response:
    """The Analytics page's numbers as CSV (core/analytics.export_table): the
    same runs, space, credits and time. CSV cells are sanitised against
    spreadsheet formula injection (see utils.csv_export)."""
    from app.core import analytics
    from app.core.dashboard import space_of
    from app.utils.csv_export import rows_to_csv
    # The page's numbers (core/analytics): its runs, space, credits and time.
    custom = bool(start_date and end_date)
    try:
        win = analytics.window_of(None if custom else (period if period in analytics.PERIODS else 30),
                                  start_date if custom else None, end_date if custom else None)
    except analytics.BadRange as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {"code": "INVALID_RANGE", "message": str(exc)}) from exc
    if source and source not in analytics.SOURCES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            {"code": "INVALID_SOURCE", "message": f"The source is one of {', '.join(analytics.SOURCES)}"})
    space = await space_of(db, current_user)
    header, rows, export_truncated = await analytics.export_table(db, current_user.id, space, win, report, agent_id, source)
    filename = {"summary": "analytics-summary", "cost_by_agent": "by-agent", "runs": "runs"}[report]
    days = win.days
    csv_text = rows_to_csv(header, rows)
    headers = {"Content-Disposition": f'attachment; filename="{filename}-{days}d.csv"'}
    if export_truncated:
        headers["X-Export-Truncated"] = "true"
    return Response(content=csv_text, media_type="text/csv", headers=headers)
