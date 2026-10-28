"""Settings › Plan & credits (docs/BILLING_PLAN.md S3–S6, S9): the summary,
the credit activity, a purchase's outcome, Manage billing at a step, a pack's
checkout — yours, or the organization's you work in, each person seeing what
they may. Stripe is replaced; Postgres tests skip unless TEST_PG_URL."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

import pytest
import stripe
from sqlalchemy import update

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pg = pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)")
NOW = datetime.now(timezone.utc)


async def _ledger(w: World, user: int, *rows: dict, org: str | None = None) -> list[str]:
    from app.models.credit_transaction import CreditTransaction
    async with w.factory() as db:
        made = [CreditTransaction(user_id=w.users[user].id, org_id=org,
                                  **{"balance_after": 0, "created_at": NOW, **r}) for r in rows]
        db.add_all(made)
        await db.commit()
        return [m.id for m in made]


async def _set(w: World, user: int, **values: Any) -> None:
    from app.models.user import User
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[user].id).values(**values))
        await db.commit()
    for k, v in values.items():
        setattr(w.users[user], k, v)


async def _run(w: World, user: int, agent: str) -> str:
    run, _ = await w.finished_run(agent, user)
    return run.id


@pg
@pytest.mark.asyncio
async def test_summary_of_your_own_credits(w, monkeypatch):
    from app.api.v1 import billing
    monkeypatch.setattr(billing.settings, "STRIPE_SECRET_KEY", "")
    await _set(w, 0, tier="pro", credits=518)   # given by an admin: no subscription
    a, b = await w.agent(0), await w.agent(0)
    ra, rb = await _run(w, 0, a), await _run(w, 0, b)
    await _ledger(w, 0,
                  *[{"type": "deduction", "amount": -1, "run_id": ra, "created_at": NOW - timedelta(days=2)} for _ in range(6)],
                  {"type": "deduction", "amount": -3, "run_id": rb, "created_at": NOW - timedelta(days=12)},
                  {"type": "refund", "amount": -1, "run_id": rb, "created_at": NOW - timedelta(days=1)},   # given back: nothing spent
                  {"type": "deduction", "amount": -5, "created_at": NOW - timedelta(days=3)},              # an eval: no run
                  {"type": "deduction", "amount": -9, "created_at": NOW - timedelta(days=40)},             # too old
                  {"type": "topup", "amount": 500, "created_at": NOW - timedelta(days=5)})
    org = await w.org(1, [0])
    await _ledger(w, 0, {"type": "deduction", "amount": -50, "created_at": NOW}, org=org)     # in the organization: not yours
    await _set(w, 0, active_org_id=None)
    w.as_user(0)
    d = (await w.client.get("/api/v1/billing/summary")).json()["data"]
    assert (d["space"], d["can_manage"], d["payments_enabled"], d["balance"]) == ("personal", True, False, 518)
    assert d["plan"] == {"tier": "pro", "source": "granted", "status": None, "renews_at": None, "ends_at": None,
                         "monthly_credits": None, "next_credits_at": None}
    s = d["spending"]
    assert (s["last_7_days"], s["last_30_days"], s["without_agent"]) == (11, 14, 5)
    assert s["by_agent"] == [{"agent_id": a, "name": s["by_agent"][0]["name"], "credits": 6},
                             {"agent_id": b, "name": s["by_agent"][1]["name"], "credits": 3}]
    assert s["per_day"] == round(14 / 30, 1) and s["lasts_days"] == int(518 // round(14 / 30, 1))
    assert d["low_credit_threshold"] == 20                       # Usage alerts' default
    assert [p["key"] for p in d["packs"]] == ["100", "500", "1500"]


@pg
@pytest.mark.asyncio
async def test_a_paying_plan_says_when_it_renews_and_what_it_adds(w, monkeypatch):
    from app.api.v1 import billing
    monkeypatch.setattr(billing.settings, "STRIPE_SECRET_KEY", "sk_test")
    await _set(w, 0, tier="pro", credits=10, stripe_customer_id="cus_p1", stripe_subscription_id="sub_p1",
               subscription_status="active", active_org_id=None)
    sub = stripe.Subscription.construct_from({"id": "sub_p1", "object": "subscription", "status": "active",
        "cancel_at_period_end": False, "items": {"object": "list", "data": [
            {"id": "si", "object": "subscription_item", "current_period_end": 1793000000}]}}, "sk_test")
    monkeypatch.setattr(stripe.Subscription, "retrieve", staticmethod(lambda *_a, **_kw: sub))
    w.as_user(0)
    plan = (await w.client.get("/api/v1/billing/summary")).json()["data"]["plan"]
    end = datetime.fromtimestamp(1793000000, timezone.utc).isoformat()
    assert plan == {"tier": "pro", "source": "stripe", "status": "active", "renews_at": end, "ends_at": None,
                    "monthly_credits": 1200, "next_credits_at": end}
    sub["cancel_at_period_end"] = True                          # cancelling: it ends, nothing more comes
    plan = (await w.client.get("/api/v1/billing/summary")).json()["data"]["plan"]
    assert (plan["renews_at"], plan["ends_at"], plan["next_credits_at"]) == (None, end, None)
    await _set(w, 0, subscription_status="past_due")
    sub["cancel_at_period_end"], sub["status"] = False, "past_due"
    plan = (await w.client.get("/api/v1/billing/summary")).json()["data"]["plan"]
    assert (plan["status"], plan["next_credits_at"]) == ("past_due", None)   # no credits until it's paid


@pg
@pytest.mark.asyncio
async def test_an_organizations_billing_its_owner_manages_and_others_see(w, monkeypatch):
    from app.api.v1 import billing
    from app.models.organization import Organization
    monkeypatch.setattr(billing.settings, "STRIPE_SECRET_KEY", "")
    org = await w.org(0, [1])
    async with w.factory() as db:
        await db.execute(update(Organization).where(Organization.id == org).values(credits=300))
        await db.commit()
    await _ledger(w, 0, {"type": "deduction", "amount": -4, "created_at": NOW}, org=org)
    await _ledger(w, 1, {"type": "deduction", "amount": -2, "created_at": NOW}, org=org)
    await _ledger(w, 1, {"type": "deduction", "amount": -7, "created_at": NOW})               # member's own, personal
    w.as_user(0)
    owner = (await w.client.get("/api/v1/billing/summary")).json()["data"]
    assert (owner["space"], owner["can_manage"], owner["spending_scope"], owner["balance"]) == ("org", True, "everyone", 300)
    assert owner["spending"]["last_7_days"] == 6 and owner["low_credit_threshold"] is None
    w.as_user(1)
    member = (await w.client.get("/api/v1/billing/summary")).json()["data"]
    assert (member["can_manage"], member["spending_scope"], member["balance"]) == (False, "yours", 300)
    assert member["spending"]["last_7_days"] == 2                # theirs in it, not the personal 7


@pg
@pytest.mark.asyncio
async def test_credit_activity_by_day(w):
    agent = await w.agent(0)
    run = await _run(w, 0, agent)
    await _set(w, 0, active_org_id=None)
    day1, day2 = NOW - timedelta(days=1), NOW - timedelta(days=3)
    await _ledger(w, 0,
                  {"type": "deduction", "amount": -1, "run_id": run, "created_at": day1, "balance_after": 99},
                  {"type": "deduction", "amount": -1, "run_id": run, "created_at": day1 + timedelta(minutes=1), "balance_after": 98},
                  # A failed run's reservation, given back: its row keeps the reservation's time but its
                  # balance is rewritten when the run ends, so it never says how the day ended.
                  {"type": "refund", "amount": -1, "run_id": run, "created_at": day1 + timedelta(minutes=2), "balance_after": 97},
                  # An image cheaper than held: one credit back, less spent, not a charge.
                  {"type": "refund", "amount": 1, "created_at": day1 + timedelta(seconds=30), "balance_after": 99},
                  {"type": "topup", "amount": 500, "description": "Purchased 500 credits", "created_at": day2,
                   "balance_after": 600, "reference_id": "cs_test_act"})
    org = await w.org(1, [0])
    await _ledger(w, 0, {"type": "deduction", "amount": -9, "created_at": day1}, org=org)
    await _set(w, 0, active_org_id=None)
    w.as_user(0)
    get = lambda **p: w.client.get("/api/v1/billing/activity", params={"tz": "UTC", **p})  # noqa: E731
    page = (await get()).json()["data"]
    first, second = page["days"]
    assert (first["spent"], first["charges"], first["given_back"], first["added"], first["balance_after"]) == (1, 2, 1, [], 98)
    assert (second["spent"], second["added"][0]["amount"], second["added"][0]["type"], second["balance_after"]) == (0, 500, "topup", 600)
    assert page["next_before"] is None
    one = (await get(days=1)).json()["data"]
    assert len(one["days"]) == 1 and one["next_before"] == first["day"]
    rest = (await get(days=1, before=one["next_before"])).json()["data"]
    assert [d["day"] for d in rest["days"]] == [second["day"]]
    assert (await get(tz="Mars/Base")).status_code == 422
    assert (await get(before="yesterday")).status_code == 422


@pg
@pytest.mark.asyncio
async def test_a_purchases_outcome_is_only_the_buyers(w, monkeypatch):
    from app.api.v1 import billing
    from app.core import rate_limit
    monkeypatch.setattr(billing.settings, "STRIPE_SECRET_KEY", "sk_test")
    limited: list[str] = []

    async def count(key: str, *_a: Any, **_kw: Any) -> None:
        limited.append(key)
    monkeypatch.setattr(rate_limit, "check_rate_limit", count)
    await _set(w, 0, active_org_id=None)
    await _ledger(w, 0, {"type": "topup", "amount": 500, "balance_after": 518, "reference_id": "cs_test_mine"})
    w.as_user(0)
    got = (await w.client.get("/api/v1/billing/checkout/cs_test_mine")).json()["data"]
    assert got == {"state": "credited", "credits": 500, "balance": 518, "org_id": None}
    w.as_user(1)
    assert (await w.client.get("/api/v1/billing/checkout/cs_test_mine")).status_code == 404

    # Not credited yet: what Stripe says about it — paid (the webhook is on its way), a debit clearing, unpaid.
    sessions = {
        "cs_test_paid": {"payment_status": "paid", "status": "complete"},
        "cs_test_debit": {"payment_status": "unpaid", "status": "complete"},
        "cs_test_open": {"payment_status": "unpaid", "status": "open"},
        "cs_test_theirs": {"payment_status": "paid", "status": "complete"},
    }

    def retrieve(sid: str, **_kw: Any) -> Any:
        owner = w.users[1].id if sid == "cs_test_theirs" else w.users[0].id
        return stripe.checkout.Session.construct_from({"id": sid, "object": "checkout.session", **sessions[sid],
                                                       "metadata": {"user_id": owner, "credits": "500"}}, "sk_test")
    monkeypatch.setattr(stripe.checkout.Session, "retrieve", staticmethod(retrieve))
    w.as_user(0)
    states = {sid: (await w.client.get(f"/api/v1/billing/checkout/{sid}")).json().get("data", {}).get("state")
              for sid in ("cs_test_paid", "cs_test_debit", "cs_test_open")}
    assert states == {"cs_test_paid": "pending", "cs_test_debit": "processing", "cs_test_open": "unpaid"}
    assert (await w.client.get("/api/v1/billing/checkout/cs_test_theirs")).status_code == 404
    assert (await w.client.get("/api/v1/billing/checkout/not-a-session")).status_code == 404
    assert limited and all(k == f"rl:checkout-outcome:{w.users[0].id}" for k in limited[2:])   # asked of the limiter


@pg
@pytest.mark.asyncio
async def test_manage_billing_opens_at_a_step_and_falls_back(w, monkeypatch):
    from app.api.v1 import billing
    monkeypatch.setattr(billing.settings, "STRIPE_SECRET_KEY", "sk_test")
    from app.core import rate_limit

    async def no_limit(*_a: Any, **_kw: Any) -> None:
        return None
    monkeypatch.setattr(rate_limit, "check_rate_limit", no_limit)
    await _set(w, 0, stripe_customer_id="cus_m1", stripe_subscription_id="sub_m1", subscription_status="past_due",
               active_org_id=None)
    made: list[dict] = []
    refuse = {"on": False}

    def create(**kw: Any) -> Any:
        if refuse["on"] and "flow_data" in kw:
            raise stripe.InvalidRequestError("subscription updates are disabled", "flow_data")
        made.append(kw)
        return SimpleNamespace(url="https://billing.stripe.test/s")
    monkeypatch.setattr(stripe.billing_portal.Session, "create", staticmethod(create))
    w.as_user(0)
    post = lambda flow=None: w.client.post("/api/v1/billing/portal", json={"flow": flow} if flow else None)  # noqa: E731

    r = (await post("payment_method")).json()["data"]          # past due: fix the card
    assert r["flow"] == "payment_method" and made[-1]["flow_data"] == {"type": "payment_method_update"}
    r = (await post("change_plan")).json()["data"]
    assert made[-1]["flow_data"]["subscription_update"] == {"subscription": "sub_m1"}
    r = (await post("cancel")).json()["data"]
    assert made[-1]["flow_data"]["subscription_cancel"] == {"subscription": "sub_m1"}
    r = (await post()).json()["data"]
    assert "flow_data" not in made[-1] and r["flow_unavailable"] is False
    refuse["on"] = True                                          # plan changes are off in Stripe's settings
    r = (await post("change_plan")).json()["data"]
    assert (r["flow"], r["flow_unavailable"]) == (None, True) and "flow_data" not in made[-1]
    assert (await w.client.post("/api/v1/billing/portal", json={"flow": "refund"})).status_code == 422
    await _set(w, 0, stripe_customer_id=None)
    assert (await post()).status_code == 400


@pg
@pytest.mark.asyncio
async def test_a_packs_checkout_is_yours_with_a_receipt_and_comes_back_with_its_session(w, monkeypatch):
    from app.api.v1 import billing
    from app.core import rate_limit
    monkeypatch.setattr(billing.settings, "STRIPE_SECRET_KEY", "sk_test")

    async def no_limit(*_a: Any, **_kw: Any) -> None:
        return None
    monkeypatch.setattr(rate_limit, "check_rate_limit", no_limit)
    await _set(w, 0, stripe_customer_id=None, active_org_id=None)
    sessions: list[dict] = []
    monkeypatch.setattr(stripe.Customer, "create", staticmethod(lambda **kw: SimpleNamespace(id="cus_new")))
    monkeypatch.setattr(stripe.checkout.Session, "create",
                        staticmethod(lambda **kw: sessions.append(kw) or SimpleNamespace(url="https://checkout.stripe.test/x")))
    w.as_user(0)
    r = await w.client.post("/api/v1/billing/checkout", json={"pack": "500"})
    assert r.status_code == 200, r.text
    kw = sessions[-1]
    assert (kw["customer"], kw["invoice_creation"], kw["metadata"]) == (
        "cus_new", {"enabled": True}, {"user_id": w.users[0].id, "credits": "500"})
    assert kw["success_url"].endswith("?checkout=success&session_id={CHECKOUT_SESSION_ID}")

    def down(**_kw: Any) -> Any:
        raise stripe.APIConnectionError("Stripe is unreachable")
    monkeypatch.setattr(stripe.checkout.Session, "create", staticmethod(down))
    r = await w.client.post("/api/v1/billing/checkout", json={"pack": "500"})
    assert r.status_code == 502 and r.json()["detail"]["code"] == "STRIPE_ERROR"


@pg
@pytest.mark.asyncio
async def test_the_transactions_api_lists_your_own_credits_only(w):
    org = await w.org(1, [0])
    await _ledger(w, 0, {"type": "deduction", "amount": -1}, {"type": "deduction", "amount": -9}, org=None)
    await _ledger(w, 0, {"type": "deduction", "amount": -50}, org=org)
    await _set(w, 0, active_org_id=None)
    w.as_user(0)
    rows = (await w.client.get("/api/v1/billing/transactions", params={"limit": 50})).json()["data"]
    assert sorted(t["amount"] for t in rows) == [-9, -1]
