import asyncio
import logging
from datetime import datetime, timezone
from typing import Literal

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
from app.schemas.responses import (
    CheckoutResponse,
    PortalResponse,
    SubscriptionResponse,
    TransactionListResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter()
settings = get_settings()

# Credit packs: key → (credits, price_cents, label)
CREDIT_PACKS: dict[str, tuple[int, int, str]] = {
    "100": (100, 500, "100 Credits"),
    "500": (500, 2200, "500 Credits"),
    "1500": (1500, 5500, "1500 Credits"),
}

# Subscription plan config
PLAN_CONFIG: dict[str, dict] = {
    "pro": {"tier": "pro", "monthly_credits": 600},
    "business": {"tier": "business", "monthly_credits": 1800},
}


def _get_price_id(plan: str) -> str:
    if plan == "pro":
        return settings.STRIPE_PRO_PRICE_ID
    if plan == "business":
        return settings.STRIPE_BUSINESS_PRICE_ID
    return ""


def _plan_from_price_id(price_id: str) -> str | None:
    if settings.STRIPE_PRO_PRICE_ID and price_id == settings.STRIPE_PRO_PRICE_ID:
        return "pro"
    if settings.STRIPE_BUSINESS_PRICE_ID and price_id == settings.STRIPE_BUSINESS_PRICE_ID:
        return "business"
    return None


class CheckoutRequest(BaseModel):
    pack: str


class SubscribeRequest(BaseModel):
    plan: Literal["pro", "business"]


# ── Credit Pack Checkout ──────────────────────────────────────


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


# ── Subscription ─────────────────────────────────────────────


async def _get_or_create_stripe_customer(user: User, db: AsyncSession) -> str:
    """Get existing or create new Stripe customer. Returns customer ID."""
    if user.stripe_customer_id:
        return user.stripe_customer_id

    loop = asyncio.get_running_loop()
    customer = await loop.run_in_executor(
        None,
        lambda: stripe.Customer.create(
            api_key=settings.STRIPE_SECRET_KEY,
            email=user.email,
            name=user.name,
            metadata={"user_id": user.id},
        ),
    )

    user.stripe_customer_id = customer.id
    await db.commit()
    return customer.id


@router.post("/subscribe", summary="Create Stripe checkout for subscription", response_model=CheckoutResponse)
async def create_subscription(
    body: SubscribeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(checkout_rate_limit),
) -> dict:
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "STRIPE_NOT_CONFIGURED", "message": "Billing is not available at this time"},
        )

    price_id = _get_price_id(body.plan)
    if not price_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "PLAN_NOT_CONFIGURED", "message": f"Plan '{body.plan}' is not configured"},
        )

    # Block if user already has an active subscription
    if current_user.subscription_status == "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "ALREADY_SUBSCRIBED", "message": "You already have an active subscription. Use the portal to manage it."},
        )

    customer_id = await _get_or_create_stripe_customer(current_user, db)

    loop = asyncio.get_running_loop()
    session = await loop.run_in_executor(
        None,
        lambda: stripe.checkout.Session.create(
            api_key=settings.STRIPE_SECRET_KEY,
            mode="subscription",
            customer=customer_id,
            line_items=[{"price": price_id, "quantity": 1}],
            metadata={"user_id": current_user.id, "plan": body.plan},
            success_url=f"{settings.FRONTEND_URL}/settings/billing?subscription=success",
            cancel_url=f"{settings.FRONTEND_URL}/settings/billing?subscription=cancel",
        ),
    )

    return {"status": "success", "data": {"url": session.url}}


@router.post("/portal", summary="Create Stripe customer portal session", response_model=PortalResponse)
async def create_portal_session(
    current_user: User = Depends(get_current_user),
) -> dict:
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "STRIPE_NOT_CONFIGURED", "message": "Billing is not available at this time"},
        )

    if not current_user.stripe_customer_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CUSTOMER", "message": "No billing account found. Subscribe to a plan first."},
        )

    loop = asyncio.get_running_loop()
    portal_session = await loop.run_in_executor(
        None,
        lambda: stripe.billing_portal.Session.create(
            api_key=settings.STRIPE_SECRET_KEY,
            customer=current_user.stripe_customer_id,
            return_url=f"{settings.FRONTEND_URL}/settings/billing",
        ),
    )

    return {"status": "success", "data": {"url": portal_session.url}}


@router.get("/subscription", summary="Get current subscription status", response_model=SubscriptionResponse)
async def get_subscription(
    current_user: User = Depends(get_current_user),
) -> dict:
    # No subscription
    if not current_user.stripe_subscription_id or current_user.tier == "free":
        return {
            "status": "success",
            "data": {
                "plan": None,
                "status": None,
                "current_period_end": None,
                "cancel_at_period_end": False,
            },
        }

    # Fetch live data from Stripe
    try:
        loop = asyncio.get_running_loop()
        sub = await loop.run_in_executor(
            None,
            lambda: stripe.Subscription.retrieve(
                current_user.stripe_subscription_id,
                api_key=settings.STRIPE_SECRET_KEY,
            ),
        )
    except stripe.StripeError:
        # Fallback to local data if Stripe is unreachable
        return {
            "status": "success",
            "data": {
                "plan": current_user.tier if current_user.tier != "free" else None,
                "status": current_user.subscription_status,
                "current_period_end": None,
                "cancel_at_period_end": False,
            },
        }

    period_end = datetime.fromtimestamp(sub.current_period_end, tz=timezone.utc) if sub.current_period_end else None

    return {
        "status": "success",
        "data": {
            "plan": current_user.tier if current_user.tier != "free" else None,
            "status": sub.status,
            "current_period_end": period_end.isoformat() if period_end else None,
            "cancel_at_period_end": sub.cancel_at_period_end,
        },
    }


# ── Webhook ──────────────────────────────────────────────────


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

    event_type = event["type"]

    if event_type == "checkout.session.completed":
        await _handle_checkout_completed(event["data"]["object"], db)
    elif event_type == "customer.subscription.created":
        await _handle_subscription_created(event["data"]["object"], db)
    elif event_type == "customer.subscription.updated":
        await _handle_subscription_updated(event["data"]["object"], db)
    elif event_type == "customer.subscription.deleted":
        await _handle_subscription_deleted(event["data"]["object"], db)
    elif event_type == "invoice.paid":
        await _handle_invoice_paid(event["data"]["object"], db)
    elif event_type == "invoice.payment_failed":
        await _handle_invoice_payment_failed(event["data"]["object"], db)

    return {"received": True}


async def _handle_checkout_completed(session: dict, db: AsyncSession) -> None:
    """Handle one-time credit pack purchase."""
    # Only process payment mode (credit packs), not subscription mode
    if session.get("mode") != "payment":
        return

    user_id = session["metadata"].get("user_id")
    credits = int(session["metadata"].get("credits", 0))
    reference_id = session["id"]

    valid_credit_amounts = {c for c, _, _ in CREDIT_PACKS.values()}
    if not user_id or credits <= 0 or credits not in valid_credit_amounts:
        logger.warning("Webhook invalid metadata (user_id=%s, credits=%s): %s", user_id, credits, session["id"])
        return

    # Idempotency check
    existing = await db.execute(
        select(CreditTransaction.id).where(CreditTransaction.reference_id == reference_id)
    )
    if existing.scalar_one_or_none():
        logger.info("Duplicate webhook for session %s, skipping", reference_id)
        return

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
        return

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


async def _find_user_by_customer_id(customer_id: str, db: AsyncSession) -> User | None:
    result = await db.execute(select(User).where(User.stripe_customer_id == customer_id))
    return result.scalar_one_or_none()


async def _handle_subscription_created(subscription: dict, db: AsyncSession) -> None:
    """Set tier and subscription fields when subscription is first created."""
    customer_id = subscription.get("customer")
    if not customer_id:
        return

    user = await _find_user_by_customer_id(customer_id, db)
    if not user:
        logger.warning("No user found for Stripe customer %s", customer_id)
        return

    # Determine plan from the first line item's price
    price_id = subscription["items"]["data"][0]["price"]["id"] if subscription.get("items", {}).get("data") else None
    plan = _plan_from_price_id(price_id) if price_id else None

    if not plan:
        logger.warning("Unknown price_id %s in subscription %s", price_id, subscription["id"])
        return

    config = PLAN_CONFIG[plan]
    user.tier = config["tier"]
    user.stripe_subscription_id = subscription["id"]
    user.subscription_status = subscription["status"]
    await db.commit()
    logger.info("Subscription created for user %s: plan=%s, status=%s", user.id, plan, subscription["status"])


async def _handle_subscription_updated(subscription: dict, db: AsyncSession) -> None:
    """Handle plan change (upgrade/downgrade) or status change."""
    customer_id = subscription.get("customer")
    if not customer_id:
        return

    user = await _find_user_by_customer_id(customer_id, db)
    if not user:
        logger.warning("No user found for Stripe customer %s", customer_id)
        return

    # Update status
    user.subscription_status = subscription["status"]
    user.stripe_subscription_id = subscription["id"]

    # Detect plan change from price
    price_id = subscription["items"]["data"][0]["price"]["id"] if subscription.get("items", {}).get("data") else None
    plan = _plan_from_price_id(price_id) if price_id else None

    if plan:
        config = PLAN_CONFIG[plan]
        if user.tier != config["tier"]:
            logger.info("User %s plan changed: %s → %s", user.id, user.tier, config["tier"])
            user.tier = config["tier"]

    # If subscription is no longer active (e.g. canceled at period end), keep tier until deletion
    await db.commit()
    logger.info("Subscription updated for user %s: status=%s", user.id, subscription["status"])


async def _handle_subscription_deleted(subscription: dict, db: AsyncSession) -> None:
    """Downgrade user to free tier when subscription ends."""
    customer_id = subscription.get("customer")
    if not customer_id:
        return

    user = await _find_user_by_customer_id(customer_id, db)
    if not user:
        logger.warning("No user found for Stripe customer %s", customer_id)
        return

    old_tier = user.tier
    user.tier = "free"
    user.stripe_subscription_id = None
    user.subscription_status = None
    await db.commit()
    logger.info("Subscription deleted for user %s: %s → free", user.id, old_tier)


async def _handle_invoice_paid(invoice: dict, db: AsyncSession) -> None:
    """Top up monthly credits on recurring invoice payment."""
    # Skip one-time payments and the first subscription invoice (credits given at creation)
    subscription_id = invoice.get("subscription")
    if not subscription_id:
        return

    # billing_reason: "subscription_cycle" = recurring, "subscription_create" = first
    billing_reason = invoice.get("billing_reason", "")
    if billing_reason != "subscription_cycle":
        return

    customer_id = invoice.get("customer")
    if not customer_id:
        return

    user = await _find_user_by_customer_id(customer_id, db)
    if not user:
        logger.warning("No user found for Stripe customer %s on invoice.paid", customer_id)
        return

    # Determine monthly credits from current tier
    config = PLAN_CONFIG.get(user.tier)
    if not config:
        logger.warning("User %s has tier '%s' with no plan config", user.id, user.tier)
        return

    monthly_credits = config["monthly_credits"]
    reference_id = invoice["id"]  # Stripe invoice ID for idempotency

    # Idempotency check
    existing = await db.execute(
        select(CreditTransaction.id).where(CreditTransaction.reference_id == reference_id)
    )
    if existing.scalar_one_or_none():
        logger.info("Duplicate invoice.paid for %s, skipping", reference_id)
        return

    # Add monthly credits
    result = await db.execute(
        update(User)
        .where(User.id == user.id)
        .values(credits=User.credits + monthly_credits)
        .returning(User.credits)
    )
    row = result.fetchone()
    if row is None:
        return

    balance_after = row[0]

    db.add(CreditTransaction(
        user_id=user.id,
        type="subscription",
        amount=monthly_credits,
        balance_after=balance_after,
        description=f"Monthly {user.tier.title()} plan credits ({monthly_credits})",
        reference_id=reference_id,
    ))
    await db.commit()
    logger.info("Added %d monthly credits to user %s (invoice %s)", monthly_credits, user.id, reference_id)


async def _handle_invoice_payment_failed(invoice: dict, db: AsyncSession) -> None:
    """Mark subscription as past_due when payment fails."""
    customer_id = invoice.get("customer")
    if not customer_id:
        return

    user = await _find_user_by_customer_id(customer_id, db)
    if not user:
        return

    user.subscription_status = "past_due"
    await db.commit()
    logger.warning("Payment failed for user %s, subscription marked past_due", user.id)


# ── Transactions ─────────────────────────────────────────────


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
