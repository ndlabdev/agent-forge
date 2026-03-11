"""Admin analytics endpoints — platform-wide statistics."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, and_, cast, Date
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.agent import Agent
from app.models.organization import Organization
from app.models.run import Run, RunStatus
from app.models.user import User
from app.schemas.admin import AdminGrowthData, AdminOverview, GrowthPoint

router = APIRouter()


@router.get("/overview")
async def get_overview(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Platform-wide overview statistics with comparison to yesterday."""
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday_start = today_start - timedelta(days=1)
    week_ago = now - timedelta(days=7)
    prev_week_start = week_ago - timedelta(days=7)

    # ── Current stats ──────────────────────────────────────────
    total_users = await db.scalar(select(func.count()).select_from(User)) or 0
    active_24h = await db.scalar(
        select(func.count()).where(User.last_login_at >= now - timedelta(hours=24))
    ) or 0
    new_users_7d = await db.scalar(
        select(func.count()).where(User.created_at >= week_ago)
    ) or 0
    total_agents = await db.scalar(
        select(func.count()).where(Agent.is_active == True)  # noqa: E712
    ) or 0
    total_orgs = await db.scalar(select(func.count()).select_from(Organization)) or 0

    runs_today = await db.scalar(
        select(func.count()).where(Run.created_at >= today_start)
    ) or 0
    credits_today = await db.scalar(
        select(func.coalesce(func.sum(Run.credits_used), 0)).where(
            Run.created_at >= today_start
        )
    ) or 0
    revenue_today = float(await db.scalar(
        select(func.coalesce(func.sum(Run.total_cost), 0)).where(
            Run.created_at >= today_start
        )
    ) or 0)

    errors_today = await db.scalar(
        select(func.count()).where(
            and_(Run.created_at >= today_start, Run.status == RunStatus.ERROR)
        )
    ) or 0
    error_rate = round(errors_today / runs_today, 4) if runs_today > 0 else 0.0

    # ── Comparison stats (yesterday / prev week) ──────────────
    runs_yesterday = await db.scalar(
        select(func.count()).where(
            and_(Run.created_at >= yesterday_start, Run.created_at < today_start)
        )
    ) or 0
    credits_yesterday = await db.scalar(
        select(func.coalesce(func.sum(Run.credits_used), 0)).where(
            and_(Run.created_at >= yesterday_start, Run.created_at < today_start)
        )
    ) or 0
    revenue_yesterday = float(await db.scalar(
        select(func.coalesce(func.sum(Run.total_cost), 0)).where(
            and_(Run.created_at >= yesterday_start, Run.created_at < today_start)
        )
    ) or 0)
    new_users_prev_7d = await db.scalar(
        select(func.count()).where(
            and_(User.created_at >= prev_week_start, User.created_at < week_ago)
        )
    ) or 0
    active_prev_24h = await db.scalar(
        select(func.count()).where(
            and_(
                User.last_login_at >= now - timedelta(hours=48),
                User.last_login_at < now - timedelta(hours=24),
            )
        )
    ) or 0

    def pct_change(current: int | float, previous: int | float) -> float | None:
        if previous == 0:
            return None
        return round(((current - previous) / previous) * 100, 1)

    return {
        "status": "success",
        "data": AdminOverview(
            total_users=total_users,
            active_users_24h=active_24h,
            active_users_24h_change=pct_change(active_24h, active_prev_24h),
            new_users_7d=new_users_7d,
            new_users_7d_change=pct_change(new_users_7d, new_users_prev_7d),
            total_agents=total_agents,
            total_orgs=total_orgs,
            total_runs_today=runs_today,
            total_runs_today_change=pct_change(runs_today, runs_yesterday),
            credits_consumed_today=credits_today,
            credits_consumed_today_change=pct_change(credits_today, credits_yesterday),
            revenue_today=revenue_today,
            revenue_today_change=pct_change(revenue_today, revenue_yesterday),
            error_rate_today=error_rate,
        ),
    }


@router.get("/growth")
async def get_growth(
    days: int = 30,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Growth trends over the last N days."""
    days = min(days, 90)
    start_date = datetime.now(timezone.utc) - timedelta(days=days)

    async def count_by_day(model, date_col):
        result = await db.execute(
            select(
                cast(date_col, Date).label("date"),
                func.count().label("count"),
            )
            .where(date_col >= start_date)
            .group_by(cast(date_col, Date))
            .order_by(cast(date_col, Date))
        )
        return [GrowthPoint(date=str(row.date), count=row.count) for row in result.all()]

    users_growth = await count_by_day(User, User.created_at)
    runs_growth = await count_by_day(Run, Run.created_at)
    agents_growth = await count_by_day(Agent, Agent.created_at)

    return {
        "status": "success",
        "data": AdminGrowthData(
            users=users_growth,
            runs=runs_growth,
            agents=agents_growth,
        ),
    }
