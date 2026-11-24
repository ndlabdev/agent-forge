"""Run on a list is charged by its model use (core/run_billing.settle_list_row),
on real Postgres: 0.1 credit a row + 1 credit per $0.01, added up over the list
and taken as whole credits. Skipped unless TEST_PG_URL."""

from __future__ import annotations

import asyncio
import math
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import select, update

from tests.test_pipeline_exec_pg import PG_URL, p  # noqa: F401 — fixtures
from tests.test_webhooks_pg import migrated  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


class List:
    """A list of *p*'s user whose rows cost what the test says."""

    def __init__(self, p: Any, monkeypatch: Any) -> None:
        from app.config import get_settings
        from app.core.engine import AgentEngine
        self.p, self.costs, self.seen = p, {}, {}
        monkeypatch.setattr(get_settings(), "FAKE_LLM_ENABLED", True)

        async def engine(_self: Any, **kw: Any) -> Any:
            from app.core.engine.result import EngineResult
            self.seen[kw["run"].task] = kw
            cost = self.costs[kw["run"].task]
            if isinstance(cost, Exception):
                raise cost
            return EngineResult(result="ok", steps=[], total_tokens=10, total_cost=cost, model_used="loadtest-fake")
        monkeypatch.setattr(AgentEngine, "run", engine)

    async def create(self) -> str:
        from app.models.batch_run import BatchRun
        self.agent_id = await self.p.agent("lister", model_preference="loadtest-fake")
        async with self.p.factory() as db:
            batch = BatchRun(agent_id=self.agent_id, user_id=self.p.user.id, status="running", total_count=10)
            db.add(batch)
            await db.commit()
            self.id = batch.id
        return self.id

    async def row(self, task: str, cost: Any, *, batch_id: str | None = None) -> Any:
        from app.models.run import Run
        self.costs[task] = cost
        async with self.p.factory() as db:
            run = Run(agent_id=self.agent_id, user_id=self.p.user.id, task=task, batch_id=batch_id or self.id)
            db.add(run)
            await db.commit()
        await self.p.execute(run.id)
        return await self.p.get(run.id)

    async def charged(self) -> tuple[float, int]:
        from app.models.batch_run import BatchRun
        async with self.p.factory() as db:
            b = (await db.execute(select(BatchRun).where(BatchRun.id == self.id))).scalar_one()
            return float(b.due_credits), b.charged_credits

    async def balance(self) -> int:
        from app.models.user import User
        async with self.p.factory() as db:
            return (await db.execute(select(User.credits).where(User.id == self.p.user.id))).scalar_one()

    async def set_balance(self, credits: int) -> None:
        from app.models.user import User
        async with self.p.factory() as db:
            await db.execute(update(User).where(User.id == self.p.user.id).values(credits=credits))
            await db.commit()


@pytest_asyncio.fixture()
async def lst(p, monkeypatch):
    made = List(p, monkeypatch)
    await made.create()
    return made


async def test_small_rows_add_up_to_whole_credits(lst):
    before = await lst.balance()
    taken = [(await lst.row(f"r{i}", 0.0002)).credits_used for i in range(10)]
    # 0.12 credits each: the first credit at once, the second when the sum passes 1.
    assert taken == [1, 0, 0, 0, 0, 0, 0, 0, 1, 0]
    assert await lst.charged() == (pytest.approx(1.2), 2)
    assert await lst.balance() == before - 2


async def test_a_list_of_one_row_costs_at_least_a_credit(lst):
    assert (await lst.row("only", 0.0)).credits_used == 1


async def test_bigger_rows_cost_their_model_use(lst):
    taken = [(await lst.row(f"r{i}", 0.02)).credits_used for i in range(3)]
    assert taken == [3, 2, 2]  # 2.1, 4.2, 6.3 → 3, 5, 7
    due, charged = await lst.charged()
    assert charged * 0.01 >= 3 * 0.02 and charged == math.ceil(due)


async def test_a_failed_row_costs_nothing(lst):
    before = await lst.balance()
    run = await lst.row("bad", RuntimeError("Gemini returned no candidates"))
    assert run.status == "error" and await lst.balance() == before and await lst.charged() == (0, 0)


async def test_a_row_stopped_at_its_cost_limit_is_charged(lst):
    from app.core.run_billing import BudgetExceeded
    exc = BudgetExceeded(0.05)
    exc.total_cost, exc.total_tokens = 0.051, 100
    before = await lst.balance()
    run = await lst.row("long", exc)
    assert run.status == "error" and run.credits_used == 6 and await lst.balance() == before - 6  # 5.2 → 6


async def test_what_couldnt_be_paid_is_taken_with_a_later_row(lst):
    await lst.set_balance(1)
    run = await lst.row("a", 0.03)  # 3.1 → 4 owed, 1 left
    assert run.credits_used == 1 and await lst.balance() == 0
    await lst.set_balance(50)
    run = await lst.row("b", 0.0)  # 3.2 → 4: the 3 still owed
    assert run.credits_used == 3 and await lst.balance() == 47
    assert (await lst.charged())[1] == 4


async def test_a_row_may_spend_only_what_the_credits_cover(lst):
    await lst.set_balance(4)
    await lst.row("a", 0.0)
    assert lst.seen["a"]["credit_budget"] == pytest.approx(0.04)


async def test_rows_ending_at_once_are_each_counted_once(lst):
    before = await lst.balance()
    await asyncio.gather(*(lst.row(f"c{i}", 0.004) for i in range(8)))  # 0.5 each
    due, charged = await lst.charged()
    assert due == pytest.approx(4.0) and charged == 4 and await lst.balance() == before - 4


async def test_the_ledger_agrees_with_the_list(lst):
    from app.models.credit_transaction import CreditTransaction
    from app.models.run import Run
    for i in range(4):
        await lst.row(f"r{i}", 0.006)
    async with lst.p.factory() as db:
        txns = list((await db.execute(
            select(CreditTransaction).join(Run, Run.id == CreditTransaction.run_id).where(Run.batch_id == lst.id)
        )).scalars())
        used = list((await db.execute(select(Run.credits_used).where(Run.batch_id == lst.id))).scalars())
    assert all(t.type == "deduction" for t in txns)
    assert -sum(t.amount for t in txns) == sum(used) == (await lst.charged())[1]


async def test_an_ordinary_run_is_priced_as_before(lst):
    from app.models.run import Run
    lst.costs["alone"] = 0.0
    async with lst.p.factory() as db:
        run = Run(agent_id=lst.agent_id, user_id=lst.p.user.id, task="alone")
        db.add(run)
        await db.commit()
    await lst.p.execute(run.id)
    from app.core.llm_router import get_credit_cost
    assert (await lst.p.get(run.id)).credits_used == get_credit_cost("loadtest-fake")
    assert await lst.charged() == (0, 0)


async def test_a_row_of_a_dear_model_holds_one_credit_not_the_models_price(lst, monkeypatch):
    from app.core import llm_router
    monkeypatch.setattr(llm_router, "get_credit_cost", lambda *_a, **_k: 5)
    await lst.set_balance(2)  # less than the model's 5 credits: the row still starts
    run = await lst.row("a", 0.001)
    assert run.status == "success" and run.credits_used == 1 and await lst.balance() == 1
