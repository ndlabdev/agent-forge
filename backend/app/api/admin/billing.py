"""Admin billing endpoints — credit adjustments and transaction log."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.credit_transaction import CreditTransaction
from app.models.organization import Organization
from app.models.user import User
from app.schemas.admin import CreditAdjustment
from app.services import admin_service

router = APIRouter()


@router.get("/transactions")
async def list_transactions(
    user_id: str | None = None,
    org_id: str | None = None,
    type: str | None = None,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List credit transactions across the platform."""
    filters = []
    if user_id:
        filters.append(CreditTransaction.user_id == user_id)
    if org_id:
        filters.append(CreditTransaction.org_id == org_id)
    if type:
        filters.append(CreditTransaction.type == type)

    count_query = select(func.count()).select_from(CreditTransaction).where(*filters)
    total = await db.scalar(count_query) or 0

    offset = (page - 1) * limit
    query = (
        select(
            CreditTransaction,
            User.email.label("user_email"),
            User.name.label("user_name"),
            User.avatar_url.label("user_avatar_url"),
            Organization.name.label("org_name"),
        )
        .outerjoin(User, CreditTransaction.user_id == User.id)
        .outerjoin(Organization, CreditTransaction.org_id == Organization.id)
        .where(*filters)
        .order_by(CreditTransaction.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    result = await db.execute(query)
    rows = result.all()

    return {
        "status": "success",
        "data": [
            {
                "id": t.id,
                "user_id": t.user_id,
                "org_id": t.org_id,
                "user_email": user_email,
                "user_name": user_name,
                "user_avatar_url": user_avatar_url,
                "org_name": org_name,
                "type": t.type,
                "amount": t.amount,
                "balance_after": t.balance_after,
                "description": t.description,
                "created_at": t.created_at,
            }
            for t, user_email, user_name, user_avatar_url, org_name in rows
        ],
        "meta": {"total": total, "page": page, "limit": limit, "total_pages": -(-total // limit) if total else 1},
    }


@router.post("/adjust-credits")
async def adjust_credits(
    data: CreditAdjustment,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Manually adjust credits for a user or organization."""
    if not data.user_id and not data.org_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "MISSING_TARGET", "message": "Provide user_id or org_id"},
        )

    target_type = "user" if data.user_id else "org"
    target_id = data.user_id or data.org_id

    if data.user_id:
        result = await db.execute(select(User).where(User.id == data.user_id))
        user = result.scalar_one_or_none()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "USER_NOT_FOUND", "message": "User not found"},
            )

        new_balance = user.credits + data.amount
        if new_balance < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INSUFFICIENT_CREDITS", "message": f"Would result in negative balance ({new_balance})"},
            )

        user.credits = new_balance
        balance_after = new_balance
    else:
        result = await db.execute(
            select(Organization).where(Organization.id == data.org_id)
        )
        org = result.scalar_one_or_none()
        if not org:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "ORG_NOT_FOUND", "message": "Organization not found"},
            )

        new_balance = org.credits + data.amount
        if new_balance < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INSUFFICIENT_CREDITS", "message": f"Would result in negative balance ({new_balance})"},
            )

        org.credits = new_balance
        balance_after = new_balance

    # Record transaction
    tx = CreditTransaction(
        user_id=data.user_id,
        org_id=data.org_id,
        type="adjustment",
        amount=data.amount,
        balance_after=balance_after,
        description=f"Admin adjustment: {data.reason}",
    )
    db.add(tx)
    await db.commit()

    await admin_service.record_admin_action(
        db, admin.id, "adjust_credits", target_type, target_id,
        request=request,
        changes={"amount": data.amount, "reason": data.reason, "balance_after": balance_after},
    )

    return {
        "status": "success",
        "message": f"Credits adjusted by {data.amount}. New balance: {balance_after}",
    }
