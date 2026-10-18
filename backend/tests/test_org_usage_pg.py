"""Organization O4 (docs/ORG_PLAN.md): the Usage page — what the
organization's credits went on, by person and by agent — and its numbers are
credit_transactions'. On real Postgres; skipped unless TEST_PG_URL is set."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy import update

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


async def _txn(w: World, who: int, org: str | None, type_: str, amount: int, run: str | None = None,
               days_ago: int = 0) -> None:
    from app.models.credit_transaction import CreditTransaction
    async with w.factory() as db:
        t = CreditTransaction(user_id=w.users[who].id, org_id=org, type=type_, amount=amount, balance_after=0,
                              run_id=run, description="t")
        db.add(t)
        await db.flush()
        if days_ago:
            await db.execute(update(CreditTransaction).where(CreditTransaction.id == t.id).values(
                created_at=datetime.now(timezone.utc) - timedelta(days=days_ago)))
        await db.commit()


async def _run(w: World, agent: str, who: int) -> str:
    from app.models.run import Run
    async with w.factory() as db:
        r = Run(agent_id=agent, user_id=w.users[who].id, task="t", status="success")
        db.add(r)
        await db.commit()
        return r.id


@pytest_asyncio.fixture()
async def spending(w):
    """An organization where an owner (0) and a member (1) spent, each kind of transaction once."""
    org = await w.org(0, [1])
    a, b = await w.agent(owner=0, org_id=org), await w.agent(owner=0, org_id=org)
    ra, rb = await _run(w, a, 0), await _run(w, b, 1)
    await _txn(w, 0, org, "deduction", -10, ra)        # spent 10 on a
    await _txn(w, 1, org, "deduction", -7, rb)         # spent 7 on b
    await _txn(w, 1, org, "reservation", -4, rb)       # held 4 on b (run not finished)
    await _txn(w, 1, org, "refund", -5, rb)            # a reservation given back: nothing
    await _txn(w, 0, org, "deduction", -6, ra)
    await _txn(w, 0, org, "refund", 2, ra)             # an image cheaper than held: 2 back
    await _txn(w, 0, org, "usage", -3)                 # older rows, no run
    await _txn(w, 0, org, "subscription", 500)         # credits added: not spending
    await _txn(w, 0, org, "deduction", -100, ra, days_ago=40)  # before the period
    await _txn(w, 0, None, "deduction", -50)           # their personal spending: not the organization's
    return org, a, b


async def test_the_numbers_are_the_transactions(w, spending):
    _, a, b = spending
    w.as_user(0)
    d = (await w.client.get("/api/v1/orgs/usage", params={"days": 30})).json()["data"]
    # 10 + 7 + 4 + 6 − 2 + 3 = 28
    assert d["total"] == 28 and d["everyone"] is True
    people = {p["user_id"]: p["credits"] for p in d["by_person"]}
    assert people == {w.users[0].id: 17, w.users[1].id: 11}
    agents = {g["agent_id"]: g["credits"] for g in d["by_agent"]}
    assert agents == {a: 14, b: 11, None: 3}
    assert sum(x["credits"] for x in d["by_day"]) == 28
    assert sum(people.values()) == sum(agents.values()) == d["total"]
    # A longer period takes in the older spending.
    assert (await w.client.get("/api/v1/orgs/usage", params={"days": 60})).json()["data"]["total"] == 128


async def test_a_member_sees_only_their_own(w, spending):
    w.as_user(1)
    d = (await w.client.get("/api/v1/orgs/usage")).json()["data"]
    assert d["everyone"] is False and d["total"] == 11
    assert [p["user_id"] for p in d["by_person"]] == [w.users[1].id]
    assert d["by_person"][0]["email"] == w.users[1].email


async def test_the_owner_and_admins_see_everyones_with_emails(w, spending):
    from app.models.org_member import OrgMember
    org, _, _ = spending
    async with w.factory() as db:
        await db.execute(update(OrgMember).where(OrgMember.org_id == org, OrgMember.user_id == w.users[1].id)
                         .values(role="admin"))
        await db.commit()
    w.as_user(1)
    d = (await w.client.get("/api/v1/orgs/usage")).json()["data"]
    assert d["everyone"] is True and d["total"] == 28 and all(p["email"] for p in d["by_person"])


async def test_someone_outside_sees_nothing(w, spending):
    w.as_user(2)
    assert (await w.client.get("/api/v1/orgs/usage")).status_code == 403
