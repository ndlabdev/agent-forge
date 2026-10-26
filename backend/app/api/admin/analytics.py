"""Admin analytics endpoints — platform-wide statistics."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, case, cast, Date, distinct, func, literal, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_read_db
from app.models.agent import Agent
from app.models.organization import Organization
from app.models.run import Run, RunStatus
from app.models.user import User
from app.schemas.admin import AdminGrowthData, AdminOverview, GrowthPoint

router = APIRouter()


@router.get("/overview")
async def get_overview(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_read_db),
) -> dict:
    """Platform-wide overview statistics with comparison to yesterday."""
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday_start = today_start - timedelta(days=1)
    week_ago = now - timedelta(days=7)
    prev_week_start = week_ago - timedelta(days=7)
    h24_ago = now - timedelta(hours=24)
    h48_ago = now - timedelta(hours=48)

    # ── Single query: all user stats ────────────────────────
    user_result = await db.execute(
        select(
            func.count(distinct(User.id)).label("total_users"),
            func.count(distinct(case(
                (User.last_login_at >= h24_ago, User.id),
            ))).label("active_24h"),
            func.count(distinct(case(
                (and_(User.last_login_at >= h48_ago, User.last_login_at < h24_ago), User.id),
            ))).label("active_prev_24h"),
            func.count(distinct(case(
                (User.created_at >= week_ago, User.id),
            ))).label("new_users_7d"),
            func.count(distinct(case(
                (and_(User.created_at >= prev_week_start, User.created_at < week_ago), User.id),
            ))).label("new_users_prev_7d"),
        )
    )
    u = user_result.one()

    # ── Single query: all run stats (today + yesterday) ─────
    run_result = await db.execute(
        select(
            func.count(case(
                (Run.created_at >= today_start, Run.id),
            )).label("runs_today"),
            func.coalesce(func.sum(case(
                (Run.created_at >= today_start, Run.credits_used),
            )), 0).label("credits_today"),
            func.coalesce(func.sum(case(
                (Run.created_at >= today_start, Run.total_cost),
            )), 0).label("revenue_today"),
            func.count(case(
                (and_(Run.created_at >= today_start, Run.status == RunStatus.ERROR), Run.id),
            )).label("errors_today"),
            func.count(case(
                (and_(Run.created_at >= yesterday_start, Run.created_at < today_start), Run.id),
            )).label("runs_yesterday"),
            func.coalesce(func.sum(case(
                (and_(Run.created_at >= yesterday_start, Run.created_at < today_start), Run.credits_used),
            )), 0).label("credits_yesterday"),
            func.coalesce(func.sum(case(
                (and_(Run.created_at >= yesterday_start, Run.created_at < today_start), Run.total_cost),
            )), 0).label("revenue_yesterday"),
        ).where(Run.created_at >= yesterday_start)
    )
    r = run_result.one()

    # ── Simple counts ───────────────────────────────────────
    counts_result = await db.execute(
        select(
            func.count(distinct(case(
                (Agent.is_active.is_(True), Agent.id),
            ))).label("total_agents"),
        ).select_from(Agent)
    )
    c = counts_result.one()
    total_orgs = await db.scalar(select(func.count()).select_from(Organization)) or 0

    # ── Build response ──────────────────────────────────────
    runs_today = r.runs_today or 0
    errors_today = r.errors_today or 0
    error_rate = round(errors_today / runs_today, 4) if runs_today > 0 else 0.0

    def pct_change(current: int | float, previous: int | float) -> float | None:
        if previous == 0:
            return None
        return round(((current - previous) / previous) * 100, 1)

    return {
        "status": "success",
        "data": AdminOverview(
            total_users=u.total_users,
            active_users_24h=u.active_24h,
            active_users_24h_change=pct_change(u.active_24h, u.active_prev_24h),
            new_users_7d=u.new_users_7d,
            new_users_7d_change=pct_change(u.new_users_7d, u.new_users_prev_7d),
            total_agents=c.total_agents,
            total_orgs=total_orgs,
            total_runs_today=runs_today,
            total_runs_today_change=pct_change(runs_today, r.runs_yesterday or 0),
            credits_consumed_today=r.credits_today,
            credits_consumed_today_change=pct_change(r.credits_today, r.credits_yesterday or 0),
            revenue_today=float(r.revenue_today),
            revenue_today_change=pct_change(float(r.revenue_today), float(r.revenue_yesterday or 0)),
            error_rate_today=error_rate,
        ),
    }


@router.get("/growth")
async def get_growth(
    days: int = Query(30, ge=1, le=90, description="Number of days to look back"),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_read_db),
) -> dict:
    """Growth trends over the last N days."""
    start_date = datetime.now(timezone.utc) - timedelta(days=days)

    # Single query: all three growth series via UNION ALL
    users_q = (
        select(
            literal("users").label("series"),
            cast(User.created_at, Date).label("date"),
            func.count().label("count"),
        )
        .where(User.created_at >= start_date)
        .group_by(cast(User.created_at, Date))
    )
    runs_q = (
        select(
            literal("runs").label("series"),
            cast(Run.created_at, Date).label("date"),
            func.count().label("count"),
        )
        .where(Run.created_at >= start_date)
        .group_by(cast(Run.created_at, Date))
    )
    agents_q = (
        select(
            literal("agents").label("series"),
            cast(Agent.created_at, Date).label("date"),
            func.count().label("count"),
        )
        .where(Agent.created_at >= start_date)
        .group_by(cast(Agent.created_at, Date))
    )

    result = await db.execute(
        union_all(users_q, runs_q, agents_q).order_by("series", "date")
    )

    # Every day of the period, 0 on a quiet one — a chart of only the busy
    # days draws them as neighbours (4 points for 30 days).
    found: dict[str, dict[str, int]] = {"users": {}, "runs": {}, "agents": {}}
    for row in result.all():
        found[row.series][str(row.date)] = row.count
    first = start_date.date()
    days_list = [str(first + timedelta(days=i)) for i in range((datetime.now(timezone.utc).date() - first).days + 1)]
    buckets: dict[str, list[GrowthPoint]] = {
        series: [GrowthPoint(date=d, count=counts.get(d, 0)) for d in days_list] for series, counts in found.items()
    }

    return {
        "status": "success",
        "data": AdminGrowthData(
            users=buckets["users"],
            runs=buckets["runs"],
            agents=buckets["agents"],
        ),
    }
