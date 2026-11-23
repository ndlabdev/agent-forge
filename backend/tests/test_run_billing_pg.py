"""A run is charged for the model use it had (core/run_billing.py), on real
Postgres: its model's credits, more when it cost more, never more than the
payer has, and a run stopped at its cost limit is charged, not refunded.
Skipped unless TEST_PG_URL."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import select, update

from tests.test_pipeline_exec_pg import PG_URL, p  # noqa: F401 — fixtures
from tests.test_webhooks_pg import migrated  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


def _result(cost: float, steps: list[dict] | None = None) -> Any:
    from app.core.engine.result import EngineResult
    return EngineResult(result="done", steps=steps or [], total_tokens=1000, total_cost=cost,
                        model_used="loadtest-fake")


async def _run(p: Any, engine: Any, monkeypatch: Any, credits: int | None = None) -> tuple[Any, int, list]:
    """Run the agent with *engine* in place of the real one; returns the run,
    the user's credits before, and the run's credit transactions."""
    from app.config import get_settings
    from app.core.engine import AgentEngine
    from app.models.credit_transaction import CreditTransaction
    from app.models.run import Run
    from app.models.user import User
    monkeypatch.setattr(get_settings(), "FAKE_LLM_ENABLED", True)
    monkeypatch.setattr(AgentEngine, "run", engine)
    agent_id = await p.agent("billed", model_preference="loadtest-fake")
    async with p.factory() as db:
        if credits is not None:
            await db.execute(update(User).where(User.id == p.user.id).values(credits=credits))
        run = Run(agent_id=agent_id, user_id=p.user.id, task="hi")
        db.add(run)
        await db.commit()
        before = (await db.execute(select(User.credits).where(User.id == p.user.id))).scalar_one()
    await p.execute(run.id)
    async with p.factory() as db:
        txns = list((await db.execute(
            select(CreditTransaction).where(CreditTransaction.run_id == run.id).order_by(CreditTransaction.created_at)
        )).scalars())
        after = (await db.execute(select(User.credits).where(User.id == p.user.id))).scalar_one()
    run = await p.get(run.id)
    assert after == before - (run.credits_used or 0), "the balance moved by what the run says it used"
    return run, before, txns


async def test_a_run_that_cost_less_than_its_credits_is_charged_its_model_credits(p, monkeypatch):
    async def cheap(self: Any, **kw: Any) -> Any:
        return _result(0.001)
    run, _, txns = await _run(p, cheap, monkeypatch)
    base = -txns[0].amount
    assert run.status == "success" and run.credits_used == base
    assert [(t.type, t.amount) for t in txns] == [("deduction", -base)]


async def test_a_run_that_cost_more_is_charged_for_its_model_use(p, monkeypatch):
    async def long(self: Any, **kw: Any) -> Any:
        return _result(0.073)  # 8 credits at $0.01
    run, _, txns = await _run(p, long, monkeypatch)
    base = -txns[0].amount
    assert run.status == "success" and run.credits_used == 8
    assert [(t.type, t.amount) for t in txns] == [("deduction", -base), ("deduction", -(8 - base))]
    assert txns[1].reference_id == f"{run.id}:over" and "$0.07" in txns[1].description


async def test_generated_images_are_not_charged_twice(p, monkeypatch):
    # $0.08 of images (charged by the tool) + $0.005 of model use.
    steps = [{"tool_calls": [{"image_generation": {"cost": 0.08, "credits": 0}}]}]

    async def with_images(self: Any, **kw: Any) -> Any:
        return _result(0.085, steps)
    run, _, txns = await _run(p, with_images, monkeypatch)
    assert run.credits_used == -txns[0].amount and len(txns) == 1


async def test_the_run_may_spend_only_what_the_credits_left_cover(p, monkeypatch):
    seen: dict = {}

    async def capture(self: Any, **kw: Any) -> Any:
        seen.update(kw)
        return _result(0.001)
    run, before, txns = await _run(p, capture, monkeypatch, credits=7)
    # 7 credits before it started: the run's reserved ones and the rest.
    assert seen["credit_budget"] == pytest.approx(0.07)


async def test_a_run_charged_more_than_is_left_takes_only_what_is_left(p, monkeypatch):
    async def long(self: Any, **kw: Any) -> Any:
        return _result(0.20)
    run, before, txns = await _run(p, long, monkeypatch, credits=5)
    assert run.credits_used == 5 and sum(-t.amount for t in txns) == 5


async def test_a_run_stopped_at_its_cost_limit_is_charged_not_refunded(p, monkeypatch):
    from app.core.run_billing import BudgetExceeded

    async def over(self: Any, **kw: Any) -> Any:
        exc = BudgetExceeded(0.05)
        exc.total_cost, exc.total_tokens, exc.steps = 0.052, 9000, [{"step": 1}]
        raise exc
    run, _, txns = await _run(p, over, monkeypatch)
    assert run.status == "error" and run.error_message.startswith("Budget limit exceeded for this run ($0.05)")
    assert run.credits_used == 6 and float(run.total_cost) == pytest.approx(0.052)
    assert all(t.type == "deduction" for t in txns)


async def test_a_run_out_of_credits_says_so(p, monkeypatch):
    from app.core.run_billing import BudgetExceeded

    async def broke(self: Any, **kw: Any) -> Any:
        exc = BudgetExceeded(kw["credit_budget"], by_credits=True)
        exc.total_cost = kw["credit_budget"]
        raise exc
    run, _, _ = await _run(p, broke, monkeypatch, credits=3)
    assert run.error_message.startswith("Not enough credits to go on") and run.credits_used == 3


async def test_a_failed_run_still_gets_its_credits_back(p, monkeypatch):
    async def broken(self: Any, **kw: Any) -> Any:
        exc = RuntimeError("Gemini returned no candidates")
        exc.total_cost = 0.30
        raise exc
    run, _, txns = await _run(p, broken, monkeypatch)
    assert run.status == "error" and (run.credits_used or 0) == 0
    assert [t.type for t in txns] == ["refund"]


async def test_a_run_stopped_after_working_is_charged_for_its_model_use(p, monkeypatch):
    from app.core import run_cancel

    async def stopped(self: Any, **kw: Any) -> Any:
        exc = run_cancel.RunCancelled(worked=True)
        exc.total_cost, exc.total_tokens = 0.041, 5000
        raise exc
    run, _, _ = await _run(p, stopped, monkeypatch)
    assert run.status == "cancelled" and run.credits_used == 5
