import asyncio
import logging

import stripe
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import select, update, func as sa_func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import checkout_rate_limit
from app.models.credit_transaction import CreditTransaction
from app.models.user import User
from app.schemas.responses import CheckoutResponse, TransactionListResponse

logger = logging.getLogger(__name__)
router = APIRouter()
settings = get_settings()

# Credit packs: key → (credits, price_cents, label)
CREDIT_PACKS: dict[str, tuple[int, int, str]] = {
    "100": (100, 500, "100 Credits"),
    "500": (500, 2200, "500 Credits"),
    "1500": (1500, 5500, "1500 Credits"),
}


class CheckoutRequest(BaseModel):
    pack: str


@router.post("/checkout", summary="Create Stripe checkout session for credits", response_model=CheckoutResponse)
async def create_checkout_session(
    body: CheckoutRequest,
    current_user: User = Depends(get_current_user),
    _: None = Depends(checkout_rate_limit),
) -> dict:
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "STRIPE_NOT_CONFIGURED", "message": "Billing is not available at this time"},
        )

    pack = CREDIT_PACKS.get(body.pack)
    if not pack:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_PACK", "message": "Invalid credit pack"},
        )

    credits, price_cents, label = pack

    loop = asyncio.get_running_loop()
    session = await loop.run_in_executor(
        None,
        lambda: stripe.checkout.Session.create(
            api_key=settings.STRIPE_SECRET_KEY,
            mode="payment",
            line_items=[{
                "price_data": {
                    "currency": "usd",
                    "product_data": {"name": label},
                    "unit_amount": price_cents,
                },
                "quantity": 1,
            }],
            metadata={"user_id": current_user.id, "credits": str(credits)},
            client_reference_id=current_user.id,
            success_url=f"{settings.FRONTEND_URL}/settings/billing?checkout=success",
            cancel_url=f"{settings.FRONTEND_URL}/settings/billing?checkout=cancel",
        ),
    )

    return {"status": "success", "data": {"url": session.url}}


@router.post("/webhook", summary="Handle Stripe webhook events", include_in_schema=False)
async def stripe_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    if not settings.STRIPE_WEBHOOK_SECRET:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "WEBHOOK_NOT_CONFIGURED", "message": "Stripe webhook is not configured"},
        )

    payload = await request.body()
    sig = request.headers.get("stripe-signature", "")

    try:
        event = stripe.Webhook.construct_event(payload, sig, settings.STRIPE_WEBHOOK_SECRET)
    except stripe.SignatureVerificationError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_SIGNATURE", "message": "Invalid webhook signature"},
        )

    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]
        user_id = session["metadata"].get("user_id")
        credits = int(session["metadata"].get("credits", 0))
        reference_id = session["id"]

        # Validate credits against known packs — don't trust metadata blindly
        valid_credit_amounts = {c for c, _, _ in CREDIT_PACKS.values()}
        if not user_id or credits <= 0 or credits not in valid_credit_amounts:
            logger.warning("Webhook invalid metadata (user_id=%s, credits=%s): %s", user_id, credits, session["id"])
            return {"received": True}

        # Idempotency check
        existing = await db.execute(
            select(CreditTransaction.id).where(CreditTransaction.reference_id == reference_id)
        )
        if existing.scalar_one_or_none():
            logger.info("Duplicate webhook for session %s, skipping", reference_id)
            return {"received": True}

        # Add credits atomically
        result = await db.execute(
            update(User)
            .where(User.id == user_id)
            .values(credits=User.credits + credits)
            .returning(User.credits)
        )
        row = result.fetchone()
        if row is None:
            logger.warning("User %s not found for credit topup", user_id)
            return {"received": True}

        balance_after = row[0]

        db.add(CreditTransaction(
            user_id=user_id,
            type="topup",
            amount=credits,
            balance_after=balance_after,
            description=f"Purchased {credits} credits",
            reference_id=reference_id,
        ))
        await db.commit()
        logger.info("Added %d credits to user %s (session %s)", credits, user_id, reference_id)

    return {"received": True}


@router.get("/transactions", summary="List credit transactions", response_model=TransactionListResponse)
async def get_transactions(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    base = CreditTransaction.user_id == current_user.id

    total = (await db.execute(
        select(sa_func.count()).select_from(CreditTransaction).where(base)
    )).scalar() or 0

    offset = (page - 1) * limit
    result = await db.execute(
        select(CreditTransaction)
        .where(base)
        .order_by(CreditTransaction.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    items = result.scalars().all()

    return {
        "status": "success",
        "data": [
            {
                "id": t.id,
                "type": t.type,
                "amount": t.amount,
                "balance_after": t.balance_after,
                "description": t.description,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in items
        ],
        "meta": {"total": total, "page": page, "limit": limit},
    }
