"""Unit tests for the Stripe webhook credit-granting handlers.

Exercises the money paths directly (the handlers take a plain dict + db session)
on an in-memory SQLite DB: idempotency, the first-month subscription grant,
order-independent plan resolution, and the payment_status gate. No network /
Stripe calls — signature verification is covered by stripe's own library.
"""

from __future__ import annotations

import uuid

import pytest
import pytest_asyncio
from sqlalchemy import JSON, event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base
from app.api.v1 import billing
from app.models.credit_transaction import CreditTransaction
from app.models.organization import Organization
from app.models.user import User

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"
engine = create_async_engine(TEST_DB_URL, echo=False)


@event.listens_for(engine.sync_engine, "connect")
def _pragma(dbapi_conn, _):
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


SessionFactory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

PRO_PRICE = "price_pro_test"
BUSINESS_PRICE = "price_business_test"


@pytest_asyncio.fixture(scope="module", autouse=True)
async def _tables():
    from sqlalchemy.dialects.postgresql import JSONB as PG_JSONB
    for table in Base.metadata.tables.values():
        for col in table.columns:
            if isinstance(col.type, PG_JSONB):
                col.type = JSON()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


@pytest.fixture(autouse=True)
def _price_ids(monkeypatch):
    # billing._plan_from_price_id reads the module-level settings object.
    monkeypatch.setattr(billing.settings, "STRIPE_PRO_PRICE_ID", PRO_PRICE)
    monkeypatch.setattr(billing.settings, "STRIPE_BUSINESS_PRICE_ID", BUSINESS_PRICE)


@pytest_asyncio.fixture()
async def db():
    async with SessionFactory() as session:
        yield session
        await session.rollback()


async def _mk_user(db, *, tier="free", credits=0, customer="cus_test", active=True) -> User:
    user = User(
        id=str(uuid.uuid4()),
        email=f"{uuid.uuid4().hex[:8]}@example.com",
        name="T",
        tier=tier,
        credits=credits,
        is_active=active,
        is_admin=False,
        is_verified=True,
        stripe_customer_id=customer,
    )
    db.add(user)
    await db.commit()
    return user


async def _credits(db, user_id: str) -> int:
    return (await db.execute(select(User.credits).where(User.id == user_id))).scalar_one()


def _checkout(session_id, user_id, credits, *, paid=True, mode="payment"):
    return {
        "id": session_id,
        "mode": mode,
        "payment_status": "paid" if paid else "unpaid",
        "metadata": {"user_id": user_id, "credits": str(credits)},
    }


def _invoice(invoice_id, customer, *, reason="subscription_cycle", price=PRO_PRICE):
    return {
        "id": invoice_id,
        "customer": customer,
        "subscription": "sub_1",
        "billing_reason": reason,
        "lines": {"data": [{"price": {"id": price}}]},
    }


# ── Credit pack checkout ──────────────────────────────────────


@pytest.mark.asyncio
async def test_checkout_grants_credits_once(db):
    user = await _mk_user(db, credits=10, customer="cus_a")
    sess = _checkout("cs_1", user.id, 500)

    await billing._handle_checkout_completed(sess, db)
    assert await _credits(db, user.id) == 510

    # Duplicate delivery of the same session → no double grant.
    await billing._handle_checkout_completed(sess, db)
    assert await _credits(db, user.id) == 510


@pytest.mark.asyncio
async def test_checkout_skips_unpaid(db):
    user = await _mk_user(db, credits=0, customer="cus_b")
    await billing._handle_checkout_completed(_checkout("cs_2", user.id, 500, paid=False), db)
    assert await _credits(db, user.id) == 0


@pytest.mark.asyncio
async def test_checkout_rejects_invalid_credit_amount(db):
    user = await _mk_user(db, credits=0, customer="cus_c")
    # 999 is not one of the configured packs → ignored.
    await billing._handle_checkout_completed(_checkout("cs_3", user.id, 999), db)
    assert await _credits(db, user.id) == 0


@pytest.mark.asyncio
async def test_checkout_ignores_subscription_mode(db):
    user = await _mk_user(db, credits=0, customer="cus_d")
    await billing._handle_checkout_completed(_checkout("cs_4", user.id, 500, mode="subscription"), db)
    assert await _credits(db, user.id) == 0


# ── Subscription invoices ─────────────────────────────────────


@pytest.mark.asyncio
async def test_invoice_first_month_grants_credits(db):
    # Regression: subscription_create must grant the first month's credits.
    user = await _mk_user(db, tier="pro", credits=0, customer="cus_e")
    await billing._handle_invoice_paid(_invoice("in_1", "cus_e", reason="subscription_create"), db)
    assert await _credits(db, user.id) == 1200  # pro monthly_credits


@pytest.mark.asyncio
async def test_invoice_cycle_grants_and_is_idempotent(db):
    user = await _mk_user(db, tier="pro", credits=100, customer="cus_f")
    inv = _invoice("in_2", "cus_f", reason="subscription_cycle")
    await billing._handle_invoice_paid(inv, db)
    assert await _credits(db, user.id) == 1300
    await billing._handle_invoice_paid(inv, db)  # duplicate
    assert await _credits(db, user.id) == 1300


@pytest.mark.asyncio
async def test_invoice_plan_derived_from_price_not_stale_tier(db):
    # Stripe may deliver invoice.paid before customer.subscription.* so the local
    # tier can still be "free"; the grant must follow the invoice's price.
    user = await _mk_user(db, tier="free", credits=0, customer="cus_g")
    await billing._handle_invoice_paid(
        _invoice("in_3", "cus_g", reason="subscription_create", price=BUSINESS_PRICE), db
    )
    assert await _credits(db, user.id) == 4000  # business monthly_credits


@pytest.mark.asyncio
async def test_invoice_skips_plan_change_proration(db):
    user = await _mk_user(db, tier="pro", credits=0, customer="cus_h")
    await billing._handle_invoice_paid(
        _invoice("in_4", "cus_h", reason="subscription_update"), db
    )
    assert await _credits(db, user.id) == 0


@pytest.mark.asyncio
async def test_invoice_unknown_customer_no_grant(db):
    # No user/org for this customer → nothing happens, no crash.
    await billing._handle_invoice_paid(_invoice("in_5", "cus_missing"), db)
    rows = (await db.execute(select(CreditTransaction).where(CreditTransaction.reference_id == "in_5"))).scalars().all()
    assert rows == []


# ── Subscription status → tier ────────────────────────────────


def _sub(sub_id, customer, status, *, price=PRO_PRICE):
    return {
        "id": sub_id,
        "customer": customer,
        "status": status,
        "items": {"data": [{"price": {"id": price}}]},
    }


@pytest.mark.asyncio
async def test_sub_created_incomplete_does_not_grant_tier(db):
    user = await _mk_user(db, tier="free", customer="cus_s1")
    await billing._handle_subscription_created(_sub("sub_1", "cus_s1", "incomplete"), db)
    assert (await db.execute(select(User.tier).where(User.id == user.id))).scalar_one() == "free"


@pytest.mark.asyncio
async def test_sub_created_active_grants_tier(db):
    user = await _mk_user(db, tier="free", customer="cus_s2")
    await billing._handle_subscription_created(_sub("sub_2", "cus_s2", "active"), db)
    assert (await db.execute(select(User.tier).where(User.id == user.id))).scalar_one() == "pro"


@pytest.mark.asyncio
async def test_sub_trialing_is_entitled(db):
    user = await _mk_user(db, tier="free", customer="cus_s3")
    await billing._handle_subscription_created(_sub("sub_3", "cus_s3", "trialing"), db)
    assert (await db.execute(select(User.tier).where(User.id == user.id))).scalar_one() == "pro"


@pytest.mark.asyncio
async def test_sub_past_due_keeps_tier_grace(db):
    user = await _mk_user(db, tier="pro", customer="cus_s4")
    await billing._handle_subscription_updated(_sub("sub_4", "cus_s4", "past_due"), db)
    assert (await db.execute(select(User.tier).where(User.id == user.id))).scalar_one() == "pro"


@pytest.mark.asyncio
async def test_sub_unpaid_downgrades_to_free(db):
    user = await _mk_user(db, tier="business", customer="cus_s5")
    await billing._handle_subscription_updated(_sub("sub_5", "cus_s5", "unpaid", price=BUSINESS_PRICE), db)
    assert (await db.execute(select(User.tier).where(User.id == user.id))).scalar_one() == "free"


@pytest.mark.asyncio
async def test_sub_canceled_downgrades_to_free(db):
    user = await _mk_user(db, tier="pro", customer="cus_s6")
    await billing._handle_subscription_updated(_sub("sub_6", "cus_s6", "canceled"), db)
    assert (await db.execute(select(User.tier).where(User.id == user.id))).scalar_one() == "free"


@pytest.mark.asyncio
async def test_sub_upgrade_pro_to_business(db):
    user = await _mk_user(db, tier="pro", customer="cus_s7")
    await billing._handle_subscription_updated(_sub("sub_7", "cus_s7", "active", price=BUSINESS_PRICE), db)
    assert (await db.execute(select(User.tier).where(User.id == user.id))).scalar_one() == "business"


# ── Stale-event guard: never strip an active customer ─────────


@pytest.mark.asyncio
async def test_stale_event_does_not_strip_active_user(db, monkeypatch):
    # A redelivered/old "canceled" event arrives, but Stripe says the sub is
    # actually still active → the paying user must KEEP their tier.
    user = await _mk_user(db, tier="business", customer="cus_s8")
    monkeypatch.setattr(billing.settings, "STRIPE_SECRET_KEY", "sk_test")

    async def fake_live(_sub_id):
        return "active"
    monkeypatch.setattr(billing, "_live_subscription_status", fake_live)

    await billing._handle_subscription_updated(_sub("sub_8", "cus_s8", "canceled", price=BUSINESS_PRICE), db)
    assert (await db.execute(select(User.tier).where(User.id == user.id))).scalar_one() == "business"


@pytest.mark.asyncio
async def test_confirmed_cancel_downgrades(db, monkeypatch):
    # Live status confirms the cancellation → downgrade proceeds.
    user = await _mk_user(db, tier="business", customer="cus_s9")
    monkeypatch.setattr(billing.settings, "STRIPE_SECRET_KEY", "sk_test")

    async def fake_live(_sub_id):
        return "canceled"
    monkeypatch.setattr(billing, "_live_subscription_status", fake_live)

    await billing._handle_subscription_updated(_sub("sub_9", "cus_s9", "canceled", price=BUSINESS_PRICE), db)
    assert (await db.execute(select(User.tier).where(User.id == user.id))).scalar_one() == "free"


@pytest.mark.asyncio
async def test_unconfirmable_lapse_keeps_tier(db, monkeypatch):
    # Stripe unreachable during a downgrade decision → keep the tier rather than
    # risk wrongly stripping a paying user (subscription.deleted is the backstop).
    user = await _mk_user(db, tier="pro", customer="cus_s10")
    monkeypatch.setattr(billing.settings, "STRIPE_SECRET_KEY", "sk_test")

    async def fake_live(_sub_id):
        return None
    monkeypatch.setattr(billing, "_live_subscription_status", fake_live)

    await billing._handle_subscription_updated(_sub("sub_10", "cus_s10", "unpaid"), db)
    assert (await db.execute(select(User.tier).where(User.id == user.id))).scalar_one() == "pro"
