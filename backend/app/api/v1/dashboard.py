"""The Dashboard's data in one call (docs/DASHBOARD_PLAN.md §7, core/dashboard)."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core import dashboard
from app.core.database import get_db
from app.models.user import User
from app.schemas.dashboard import DashboardSummaryResponse

router = APIRouter()


@router.get("/summary", summary="What needs you, what is running, and how the period went",
            response_model=DashboardSummaryResponse)
async def get_summary(
    period: int = Query(default=7, description="Days the numbers and the chart cover: 7 or 30"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if period not in (7, 30):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            {"code": "INVALID_PERIOD", "message": "The period is 7 or 30 days"})
    return {"status": "success", "data": await dashboard.summary(db, current_user, period)}
