import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.credit_transaction import CreditTransaction
from app.models.usage_alert import UsageAlert
from app.models.user import User
from app.schemas.usage_alert import UsageAlertOut, UsageAlertUpdate

logger = logging.getLogger(__name__)

router = APIRouter()

_DEFAULTS = UsageAlertUpdate()


async def _get_monthly_spending(db: AsyncSession, user_id: str) -> int:
    """Sum of credit deductions for current calendar month."""
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    result = await db.execute(
        select(func.coalesce(func.sum(func.abs(CreditTransaction.amount)), 0))
        .where(
            CreditTransaction.user_id == user_id,
            CreditTransaction.type == "deduction",
            CreditTransaction.created_at >= month_start,
        )
    )
    return int(result.scalar() or 0)


def _build_response(alert: UsageAlert | None, user_id: str, monthly_spending: int) -> dict:
    """Build consistent API response for both GET and PUT."""
    if not alert:
        data = _DEFAULTS.model_dump()
        data.update(
            id=None, user_id=user_id, monthly_spending=monthly_spending,
            last_low_credit_alert_at=None, last_budget_alert_at=None,
            created_at=None, updated_at=None,
        )
        return {"data": data}

    out = UsageAlertOut.model_validate(alert)
    out.monthly_spending = monthly_spending
    return {"data": out.model_dump()}


@router.get("", summary="Get usage alert settings")
async def get_usage_alert(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(UsageAlert).where(UsageAlert.user_id == current_user.id)
    )
    alert = result.scalar_one_or_none()
    monthly_spending = await _get_monthly_spending(db, current_user.id)
    return _build_response(alert, current_user.id, monthly_spending)


@router.put("", summary="Update usage alert settings")
async def update_usage_alert(
    body: UsageAlertUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(UsageAlert).where(UsageAlert.user_id == current_user.id)
    )
    alert = result.scalar_one_or_none()

    if alert:
        for key, val in body.model_dump().items():
            setattr(alert, key, val)
    else:
        alert = UsageAlert(user_id=current_user.id, **body.model_dump())
        db.add(alert)

    await db.commit()
    await db.refresh(alert)

    monthly_spending = await _get_monthly_spending(db, current_user.id)
    return _build_response(alert, current_user.id, monthly_spending)
