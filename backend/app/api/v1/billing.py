import asyncio
import logging
from datetime import datetime, timezone
from typing import Literal

import stripe
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import select, update, func as sa_func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_org_owner, require_scope
from app.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import checkout_rate_limit, stripe_portal_rate_limit
from app.models.credit_transaction import CreditTransaction
from app.models.org_member import OrgMember
from app.models.organization import Organization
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

# Set global Stripe timeout to prevent hung threads in executor
stripe.max_network_retries = 2
stripe.DEFAULT_TIMEOUT = 30

# Credit packs: key → (credits, price_cents, label)
CREDIT_PACKS: dict[str, tuple[int, int, str]] = {
    "100": (100, 500, "100 Credits"),
    "500": (500, 2200, "500 Credits"),
    "1500": (1500, 5500, "1500 Credits"),
}

# Subscription plan config. Allowances tuned in 2026-05 — see docs/PRICING.md.
# Pro: ~13 Sonnet runs/day; Business: ~44 Sonnet runs/day. Gross margin
# stays healthy (~77% Pro, ~74% Business) while pulling $/run into the
# "premium fine" zone (~$0.06) vs. the previous "danger zone" ($0.12).
PLAN_CONFIG: dict[str, dict] = {
    "pro": {"tier": "pro", "monthly_credits": 1200},
    "business": {"tier": "business", "monthly_credits": 4000},
}

# Stripe subscription statuses that still grant the paid tier. "past_due" is
# kept entitled deliberately: it's Stripe's dunning/grace window while the card
# is being retried. Once Stripe gives up the subscription moves to "unpaid" /
# "canceled" (or fails to start: "incomplete"/"incomplete_expired"), and the
# tier drops to free. Entitlement is enforced via the stored `tier`, which these
# webhook handlers keep accurate — so admin-comped accounts (tier set with no
# subscription) are unaffected.
_ENTITLED_SUB_STATUSES = frozenset({"active", "trialing", "past_due"})


# A subscription in these states still exists and bills (or will retry): a
# second checkout would charge twice. "incomplete" (first payment never made)
# is not here — it expires by itself, and a new checkout is the way to retry.
_LIVE_SUB_STATUSES = frozenset({"active", "trialing", "past_due", "unpaid"})


def _has_live_subscription(subscription_id: str | None, status: str | None) -> bool:
    return bool(subscription_id) and status in _LIVE_SUB_STATUSES


def _entitled_tier(plan: str | None, status: str | None) -> str | None:
    """Resolve the tier a subscription should grant given its Stripe status.

    Returns "free" if the status is not entitled (lapsed/incomplete); the plan's
    tier if entitled and the plan is known; or None if entitled but the plan
    can't be determined (caller should leave the current tier untouched)."""
    if status not in _ENTITLED_SUB_STATUSES:
        return "free"
    if plan:
        return PLAN_CONFIG[plan]["tier"]
    return None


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
    pack: Literal["100", "500", "1500"]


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

    # One subscription at a time: change or fix it in the portal instead.
    if _has_live_subscription(current_user.stripe_subscription_id, current_user.subscription_status):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "ALREADY_SUBSCRIBED", "message": "You already have a subscription. Change it from Manage billing."},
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
    _: None = Depends(stripe_portal_rate_limit),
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

    end = _period_end(sub)
    period_end = datetime.fromtimestamp(end, tz=timezone.utc) if end else None

    return {
        "status": "success",
        "data": {
            "plan": current_user.tier if current_user.tier != "free" else None,
            "status": sub.get("status"),
            "current_period_end": period_end.isoformat() if period_end else None,
            "cancel_at_period_end": bool(sub.get("cancel_at_period_end")),
        },
    }


# ── Org Billing ──────────────────────────────────────────────


async def _get_or_create_org_stripe_customer(org: Organization, user: User, db: AsyncSession) -> str:
    """Get existing or create new Stripe customer for org."""
    if org.stripe_customer_id:
        return org.stripe_customer_id

    loop = asyncio.get_running_loop()
    customer = await loop.run_in_executor(
        None,
        lambda: stripe.Customer.create(
            api_key=settings.STRIPE_SECRET_KEY,
            email=user.email,
            name=f"{org.name} (Org)",
            metadata={"org_id": org.id, "owner_id": user.id},
        ),
    )

    org.stripe_customer_id = customer.id
    await db.commit()
    return customer.id


@router.post("/org/checkout", summary="Purchase credits for org", response_model=CheckoutResponse)
async def org_checkout(
    body: CheckoutRequest,
    owner_data: tuple[User, OrgMember, Organization] = Depends(require_org_owner),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(checkout_rate_limit),
) -> dict:
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "STRIPE_NOT_CONFIGURED", "message": "Billing is not available"},
        )

    current_user, _, org = owner_data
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
                    "product_data": {"name": f"{label} (Org: {org.name})"},
                    "unit_amount": price_cents,
                },
                "quantity": 1,
            }],
            metadata={"org_id": org.id, "credits": str(credits), "user_id": current_user.id},
            client_reference_id=org.id,
            success_url=f"{settings.FRONTEND_URL}/settings/billing?checkout=success",
            cancel_url=f"{settings.FRONTEND_URL}/settings/billing?checkout=cancel",
        ),
    )

    return {"status": "success", "data": {"url": session.url}}


@router.post("/org/subscribe", summary="Create org subscription", response_model=CheckoutResponse)
async def org_subscribe(
    body: SubscribeRequest,
    owner_data: tuple[User, OrgMember, Organization] = Depends(require_org_owner),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(checkout_rate_limit),
) -> dict:
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "STRIPE_NOT_CONFIGURED", "message": "Billing is not available"},
        )

    current_user, _, org = owner_data
    price_id = _get_price_id(body.plan)
    if not price_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "PLAN_NOT_CONFIGURED", "message": f"Plan '{body.plan}' is not configured"},
        )

    if _has_live_subscription(org.stripe_subscription_id, org.subscription_status):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "ALREADY_SUBSCRIBED", "message": "The organization already has a subscription. Change it from Manage billing."},
        )

    customer_id = await _get_or_create_org_stripe_customer(org, current_user, db)

    loop = asyncio.get_running_loop()
    session = await loop.run_in_executor(
        None,
        lambda: stripe.checkout.Session.create(
            api_key=settings.STRIPE_SECRET_KEY,
            mode="subscription",
            customer=customer_id,
            line_items=[{"price": price_id, "quantity": 1}],
            metadata={"org_id": org.id, "plan": body.plan},
            success_url=f"{settings.FRONTEND_URL}/settings/billing?subscription=success",
            cancel_url=f"{settings.FRONTEND_URL}/settings/billing?subscription=cancel",
        ),
    )

    return {"status": "success", "data": {"url": session.url}}


@router.post("/org/portal", summary="Stripe portal for org", response_model=PortalResponse)
async def org_portal(
    owner_data: tuple[User, OrgMember, Organization] = Depends(require_org_owner),
    _: None = Depends(stripe_portal_rate_limit),
) -> dict:
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "STRIPE_NOT_CONFIGURED", "message": "Billing is not available"},
        )

    _, _, org = owner_data
    if not org.stripe_customer_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CUSTOMER", "message": "No billing account found for this org"},
        )

    loop = asyncio.get_running_loop()
    portal_session = await loop.run_in_executor(
        None,
        lambda: stripe.billing_portal.Session.create(
            api_key=settings.STRIPE_SECRET_KEY,
            customer=org.stripe_customer_id,
            return_url=f"{settings.FRONTEND_URL}/settings/billing",
        ),
    )

    return {"status": "success", "data": {"url": portal_session.url}}


@router.get("/org/subscription", summary="Get org subscription status", response_model=SubscriptionResponse)
async def org_subscription(
    owner_data: tuple[User, OrgMember, Organization] = Depends(require_org_owner),
) -> dict:
    _, _, org = owner_data

    if not org.stripe_subscription_id:
        return {
            "status": "success",
            "data": {
                "plan": None,
                "status": None,
                "current_period_end": None,
                "cancel_at_period_end": False,
            },
        }

    try:
        loop = asyncio.get_running_loop()
        sub = await loop.run_in_executor(
            None,
            lambda: stripe.Subscription.retrieve(
                org.stripe_subscription_id,
                api_key=settings.STRIPE_SECRET_KEY,
            ),
        )
    except stripe.StripeError:
        return {
            "status": "success",
            "data": {
                "plan": org.tier,
                "status": org.subscription_status,
                "current_period_end": None,
                "cancel_at_period_end": False,
            },
        }

    end = _period_end(sub)
    period_end = datetime.fromtimestamp(end, tz=timezone.utc) if end else None

    return {
        "status": "success",
        "data": {
            "plan": org.tier,
            "status": sub.get("status"),
            "current_period_end": period_end.isoformat() if period_end else None,
            "cancel_at_period_end": bool(sub.get("cancel_at_period_end")),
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

    if event_type in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
        # A delayed payment (a bank debit) completes "unpaid" and is granted when
        # it succeeds; the reference (the session id) keeps it to one grant.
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


async def _commit_idempotent(db: AsyncSession, reference_id: str) -> bool:
    """Commit a credit grant, treating a duplicate reference_id as a no-op.

    The unique index on credit_transactions.reference_id is the real idempotency
    guard: if two duplicate webhook deliveries race past the up-front existence
    check, the second commit hits the constraint and is rolled back here — so
    credits are granted exactly once and Stripe gets a clean 200 (not a 500).
    Returns True if this call performed the grant, False if it was a duplicate.
    """
    try:
        await db.commit()
        return True
    except IntegrityError:
        await db.rollback()
        logger.info("Concurrent duplicate webhook for %s — ignored", reference_id)
        return False


# ── Reading Stripe objects across API versions ────────────────
#
# Since API 2025-03-31 (the library pins 2026-02-25.clover) Stripe moved:
# - invoice.subscription → invoice.parent.subscription_details.subscription;
# - an invoice line's price → line.pricing.price_details.price (an id);
# - subscription.current_period_end → each item's current_period_end.
# A webhook endpoint sends the shape of ITS API version, which may be either,
# so every read below accepts both (docs/BILLING_PLAN.md E1–E3).


def _id_of(value: object) -> str | None:
    """A Stripe reference: an id string, or an expanded object with an id."""
    if isinstance(value, str):
        return value or None
    if isinstance(value, dict):
        return value.get("id") or None
    return None


def _invoice_subscription_id(invoice: dict) -> str | None:
    """The subscription an invoice bills, in either shape."""
    old = _id_of(invoice.get("subscription"))
    if old:
        return old
    details = ((invoice.get("parent") or {}).get("subscription_details") or {})
    return _id_of(details.get("subscription"))


def _line_price_id(line: dict) -> str | None:
    """An invoice line's price, in either shape."""
    for value in (line.get("price"), line.get("plan"),
                  ((line.get("pricing") or {}).get("price_details") or {}).get("price")):
        price_id = _id_of(value)
        if price_id:
            return price_id
    return None


def _period_end(sub: dict) -> int | None:
    """When a subscription's current period ends (unix seconds), in either shape."""
    end = sub.get("current_period_end")
    if end:
        return int(end)
    items = ((sub.get("items") or {}).get("data")) or []
    ends = [int(i.get("current_period_end")) for i in items if i.get("current_period_end")]
    return max(ends) if ends else None


def _plan_from_invoice(invoice: dict) -> str | None:
    """Map a subscription invoice's line price_id to a known plan.

    Derived from the invoice itself (not the local tier) so monthly credits are
    correct even if Stripe delivers invoice.paid before customer.subscription.*
    (event ordering is not guaranteed)."""
    lines = (invoice.get("lines") or {}).get("data") or []
    for line in lines:
        price_id = _line_price_id(line)
        if price_id:
            mapped = _plan_from_price_id(price_id)
            if mapped:
                return mapped
    return None


async def _handle_checkout_completed(session: dict, db: AsyncSession) -> None:
    """Handle one-time credit pack purchase (user or org)."""
    # Only process payment mode (credit packs), not subscription mode
    if session.get("mode") != "payment":
        return

    # Only grant credits once the payment has actually cleared. With delayed /
    # async payment methods (e.g. bank debits) the session can complete while
    # still "unpaid"; granting then would hand out credits for money that may
    # never arrive. Card payments are "paid" here, so this is a safe gate.
    if session.get("payment_status") != "paid":
        logger.info(
            "checkout.session.completed not paid (status=%s) session=%s — skipping",
            session.get("payment_status"), session.get("id"),
        )
        return

    metadata = session.get("metadata", {})
    org_id = metadata.get("org_id")
    user_id = metadata.get("user_id")
    reference_id = session["id"]

    try:
        credits = int(metadata.get("credits", 0))
    except (ValueError, TypeError):
        logger.warning("Webhook non-numeric credits metadata: %s", metadata.get("credits"))
        return

    valid_credit_amounts = {c for c, _, _ in CREDIT_PACKS.values()}
    if credits <= 0 or credits not in valid_credit_amounts:
        logger.warning("Webhook invalid metadata (credits=%s): %s", credits, session["id"])
        return

    # Idempotency check
    existing = await db.execute(
        select(CreditTransaction.id).where(CreditTransaction.reference_id == reference_id)
    )
    if existing.scalar_one_or_none():
        logger.info("Duplicate webhook for session %s, skipping", reference_id)
        return

    if org_id:
        # Org credit topup
        result = await db.execute(
            update(Organization)
            .where(Organization.id == org_id)
            .values(credits=Organization.credits + credits)
            .returning(Organization.credits)
        )
        row = result.fetchone()
        if row is None:
            logger.warning("Org %s not found for credit topup", org_id)
            return

        balance_after = row[0]
        db.add(CreditTransaction(
            user_id=user_id,
            org_id=org_id,
            type="topup",
            amount=credits,
            balance_after=balance_after,
            description=f"Purchased {credits} org credits",
            reference_id=reference_id,
        ))
        if not await _commit_idempotent(db, reference_id):
            return
        logger.info("Added %d credits to org %s (session %s)", credits, org_id, reference_id)
    else:
        # User credit topup
        if not user_id:
            logger.warning("Webhook missing user_id: %s", session["id"])
            return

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
        if not await _commit_idempotent(db, reference_id):
            return
        logger.info("Added %d credits to user %s (session %s)", credits, user_id, reference_id)


async def _find_user_by_customer_id(customer_id: str, db: AsyncSession) -> User | None:
    result = await db.execute(select(User).where(User.stripe_customer_id == customer_id))
    return result.scalar_one_or_none()


async def _find_org_by_customer_id(customer_id: str, db: AsyncSession) -> Organization | None:
    result = await db.execute(select(Organization).where(Organization.stripe_customer_id == customer_id))
    return result.scalar_one_or_none()


async def _handle_subscription_created(subscription: dict, db: AsyncSession) -> None:
    """Set tier and subscription fields when subscription is first created."""
    customer_id = subscription.get("customer")
    if not customer_id:
        return

    price_id = subscription["items"]["data"][0]["price"]["id"] if subscription.get("items", {}).get("data") else None
    plan = _plan_from_price_id(price_id) if price_id else None
    if not plan:
        logger.warning("Unknown price_id %s in subscription %s", price_id, subscription["id"])
        return

    status_str = subscription["status"]
    # Only grant the paid tier once the subscription is actually entitled — an
    # "incomplete" subscription (first payment not yet succeeded) must not unlock
    # paid features until it becomes active.
    target_tier = _entitled_tier(plan, status_str) or "free"

    # Check org first, then user
    org = await _find_org_by_customer_id(customer_id, db)
    if org:
        org.tier = target_tier
        org.stripe_subscription_id = subscription["id"]
        org.subscription_status = status_str
        await db.commit()
        logger.info("Org subscription created for org %s: plan=%s tier=%s status=%s", org.id, plan, target_tier, status_str)
        return

    user = await _find_user_by_customer_id(customer_id, db)
    if not user:
        logger.warning("No user/org found for Stripe customer %s", customer_id)
        return

    user.tier = target_tier
    user.stripe_subscription_id = subscription["id"]
    user.subscription_status = status_str
    await db.commit()
    logger.info("Subscription created for user %s: plan=%s tier=%s status=%s", user.id, plan, target_tier, status_str)


async def _live_subscription_status(subscription_id: str) -> str | None:
    """Fetch the current status of a subscription straight from Stripe.

    Returns None if it can't be retrieved (so callers can choose the safe,
    entitlement-preserving path on error)."""
    try:
        loop = asyncio.get_running_loop()
        sub = await loop.run_in_executor(
            None,
            lambda: stripe.Subscription.retrieve(subscription_id, api_key=settings.STRIPE_SECRET_KEY),
        )
        return sub.get("status") if isinstance(sub, dict) else getattr(sub, "status", None)
    except Exception:
        logger.warning("Could not re-fetch subscription %s for downgrade confirmation", subscription_id, exc_info=True)
        return None


async def _resolve_update_tier(subscription_id: str, plan: str | None, status_str: str) -> tuple[str, str | None]:
    """Resolve (status_to_store, target_tier) for a subscription.updated event.

    Critically, before ANY downgrade to free we re-confirm the live status from
    Stripe — so a stale / out-of-order / redelivered webhook (e.g. an old
    `past_due` arriving after the card was fixed and the sub is `active` again)
    can never strip a paying customer's entitlements. On a confirmed lapse the
    downgrade proceeds; if Stripe can't be reached we leave the tier unchanged
    (target=None) rather than risk a wrongful downgrade — `subscription.deleted`
    remains the backstop for real cancellations."""
    target = _entitled_tier(plan, status_str)
    if target != "free" or not settings.STRIPE_SECRET_KEY:
        return status_str, target

    live = await _live_subscription_status(subscription_id)
    if live is None:
        return status_str, None  # unconfirmed → don't strip entitlements
    if live in _ENTITLED_SUB_STATUSES:
        # Stale event: the subscription is actually still in good standing.
        return live, _entitled_tier(plan, live)
    return live, "free"


async def _handle_subscription_updated(subscription: dict, db: AsyncSession) -> None:
    """Handle plan change (upgrade/downgrade) or status change."""
    customer_id = subscription.get("customer")
    if not customer_id:
        return

    price_id = subscription["items"]["data"][0]["price"]["id"] if subscription.get("items", {}).get("data") else None
    plan = _plan_from_price_id(price_id) if price_id else None

    # Resolve the tier from (plan, status): handles upgrade, downgrade, AND a
    # lapse to free when unpaid/canceled/incomplete — with a live re-confirm
    # before any downgrade so a stale event can't strip an active customer.
    # target_tier None means "leave the current tier as-is".
    status_str, target_tier = await _resolve_update_tier(
        subscription["id"], plan, subscription["status"]
    )

    # Check org first
    org = await _find_org_by_customer_id(customer_id, db)
    if org:
        org.subscription_status = status_str
        org.stripe_subscription_id = subscription["id"]
        if target_tier is not None and org.tier != target_tier:
            logger.info("Org %s tier changed: %s → %s (status=%s)", org.id, org.tier, target_tier, status_str)
            org.tier = target_tier
        await db.commit()
        logger.info("Org subscription updated for org %s: status=%s tier=%s", org.id, status_str, org.tier)
        return

    user = await _find_user_by_customer_id(customer_id, db)
    if not user:
        logger.warning("No user/org found for Stripe customer %s", customer_id)
        return

    user.subscription_status = status_str
    user.stripe_subscription_id = subscription["id"]
    if target_tier is not None and user.tier != target_tier:
        logger.info("User %s tier changed: %s → %s (status=%s)", user.id, user.tier, target_tier, status_str)
        user.tier = target_tier

    await db.commit()
    logger.info("Subscription updated for user %s: status=%s tier=%s", user.id, status_str, user.tier)


async def _handle_subscription_deleted(subscription: dict, db: AsyncSession) -> None:
    """Downgrade to free/default tier when subscription ends."""
    customer_id = subscription.get("customer")
    if not customer_id:
        return

    org = await _find_org_by_customer_id(customer_id, db)
    if org:
        old_tier = org.tier
        org.tier = "free"
        org.stripe_subscription_id = None
        org.subscription_status = None
        await db.commit()
        logger.info("Org subscription deleted for org %s: %s → free", org.id, old_tier)
        return

    user = await _find_user_by_customer_id(customer_id, db)
    if not user:
        logger.warning("No user/org found for Stripe customer %s", customer_id)
        return

    old_tier = user.tier
    user.tier = "free"
    user.stripe_subscription_id = None
    user.subscription_status = None
    await db.commit()
    logger.info("Subscription deleted for user %s: %s → free", user.id, old_tier)


async def _handle_invoice_paid(invoice: dict, db: AsyncSession) -> None:
    """Top up monthly credits on recurring invoice payment."""
    subscription_id = _invoice_subscription_id(invoice)
    if not subscription_id:
        return

    # Grant on the first invoice (subscription_create) AND each renewal
    # (subscription_cycle). Proration invoices from mid-cycle plan changes
    # (subscription_update) are deliberately excluded so credits can't be farmed
    # by repeatedly switching plans.
    billing_reason = invoice.get("billing_reason", "")
    if billing_reason not in ("subscription_create", "subscription_cycle"):
        return

    customer_id = invoice.get("customer")
    if not customer_id:
        return

    reference_id = invoice["id"]

    # Idempotency check
    existing = await db.execute(
        select(CreditTransaction.id).where(CreditTransaction.reference_id == reference_id)
    )
    if existing.scalar_one_or_none():
        logger.info("Duplicate invoice.paid for %s, skipping", reference_id)
        return

    # Derive the plan from the invoice's price (order-independent) and fall back
    # to the locally-stored tier only if the price isn't recognized.
    invoice_plan = _plan_from_invoice(invoice)

    # Check org first
    org = await _find_org_by_customer_id(customer_id, db)
    if org:
        config = PLAN_CONFIG.get(invoice_plan) or PLAN_CONFIG.get(org.tier)
        if not config:
            logger.warning("Org %s: no plan config (invoice_plan=%s, tier=%s)", org.id, invoice_plan, org.tier)
            return

        monthly_credits = config["monthly_credits"]
        result = await db.execute(
            update(Organization)
            .where(Organization.id == org.id)
            .values(credits=Organization.credits + monthly_credits)
            .returning(Organization.credits)
        )
        row = result.fetchone()
        if row is None:
            return

        db.add(CreditTransaction(
            user_id=org.owner_id,
            org_id=org.id,
            type="subscription",
            amount=monthly_credits,
            balance_after=row[0],
            description=f"Monthly org {config['tier'].title()} plan credits ({monthly_credits})",
            reference_id=reference_id,
        ))
        if not await _commit_idempotent(db, reference_id):
            return
        logger.info("Added %d monthly credits to org %s (invoice %s, reason %s)",
                    monthly_credits, org.id, reference_id, billing_reason)
        return

    user = await _find_user_by_customer_id(customer_id, db)
    if not user or not user.is_active:
        logger.warning("No active user/org found for Stripe customer %s on invoice.paid", customer_id)
        return

    config = PLAN_CONFIG.get(invoice_plan) or PLAN_CONFIG.get(user.tier)
    if not config:
        logger.warning("User %s: no plan config (invoice_plan=%s, tier=%s)", user.id, invoice_plan, user.tier)
        return

    monthly_credits = config["monthly_credits"]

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
        description=f"Monthly {config['tier'].title()} plan credits ({monthly_credits})",
        reference_id=reference_id,
    ))
    if not await _commit_idempotent(db, reference_id):
        return
    logger.info("Added %d monthly credits to user %s (invoice %s, reason %s)",
                monthly_credits, user.id, reference_id, billing_reason)


async def _handle_invoice_payment_failed(invoice: dict, db: AsyncSession) -> None:
    """Mark subscription as past_due when payment fails."""
    customer_id = invoice.get("customer")
    if not customer_id:
        return

    org = await _find_org_by_customer_id(customer_id, db)
    if org:
        org.subscription_status = "past_due"
        await db.commit()
        logger.warning("Payment failed for org %s, subscription marked past_due", org.id)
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
    current_user: User = Depends(require_scope("usage:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Your own credits: the ledger, newest first, and the balance (meta.balance)."""
    from app.core import key_scope
    scope = key_scope.current()
    if scope is not None and scope.org_id is not None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "PERSONAL_ONLY", "message": "These are your own credits: use a key of your own space"})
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
        "meta": {"total": total, "page": page, "limit": limit, "balance": current_user.credits},
    }
