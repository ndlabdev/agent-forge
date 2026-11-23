"""What a run is charged for its model use.

A run costs its model's credits (1, 3, 5…) — or more, when what it spent on
the model is worth more than those credits: ceil(cost / CREDIT_VALUE_USD).
Generated images are left out (each is charged its own credits by the tool).
With your own key, nothing.

And a run can't spend more than its payer can pay: its cost limit is the
agent's, or what the credits left (with the ones reserved) cover — whichever
is less. So a run never costs the platform more than it brings in.
"""
from __future__ import annotations

import logging
import math

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.credit_transaction import CreditTransaction
from app.models.organization import Organization
from app.models.user import User

logger = logging.getLogger(__name__)

# Shown to the person (app/core/providers/errors.py keeps both as they are).
AGENT_LIMIT_MESSAGE = "Budget limit exceeded for this run"
CREDITS_LIMIT_MESSAGE = "Not enough credits to go on"


class BudgetExceeded(RuntimeError):
    """The run reached its cost limit. It did the work up to there, so it is
    charged for it (unlike a run that failed). *by_credits*: the limit was
    what the credits left could pay, not the agent's own."""

    def __init__(self, limit_usd: float, by_credits: bool = False) -> None:
        self.limit_usd = limit_usd
        self.by_credits = by_credits
        if by_credits:
            super().__init__(f"{CREDITS_LIMIT_MESSAGE}: this run used the ${limit_usd:.2f} "
                             "of model use your credits cover. Add credits to run it again.")
        else:
            super().__init__(f"{AGENT_LIMIT_MESSAGE} (${limit_usd:.2f}). Raise the agent's cost limit to let it go further.")


def credit_value() -> float:
    return float(get_settings().CREDIT_VALUE_USD)


def model_cost(total_cost: float | None, steps: list[dict] | None) -> float:
    """The run's cost without its generated images (they carry their own credits)."""
    images = sum(
        float((call.get("image_generation") or {}).get("cost") or 0)
        for step in steps or [] for call in step.get("tool_calls") or []
    )
    return max(0.0, float(total_cost or 0) - images)


def credits_for(base: int, cost: float) -> int:
    """Credits for a run whose model costs *base* credits and whose model use
    cost *cost* dollars. 0 when *base* is 0 (your own key)."""
    if base <= 0:
        return 0
    # round() first: 0.03 / 0.01 is 2.9999999999999996 in floats.
    return max(base, math.ceil(round(cost / credit_value(), 6)))


def affordable_usd(balance: int, reserved: int) -> float:
    """The model use the payer's credits can pay for: what's left plus what
    this run has reserved."""
    return max(0, balance + reserved) * credit_value()


async def balance(db: AsyncSession, txn: CreditTransaction) -> int:
    """Credits left with whoever pays for the run reserved by *txn*."""
    if txn.org_id:
        value = (await db.execute(select(Organization.credits).where(Organization.id == txn.org_id))).scalar()
    else:
        value = (await db.execute(select(User.credits).where(User.id == txn.user_id))).scalar()
    return int(value or 0)


async def charge_over(
    db: AsyncSession, txn: CreditTransaction, extra: int, *, run_id: str, cost: float, base: int,
) -> int:
    """Take *extra* credits beyond the run's reservation — as many as are left,
    never below zero. Returns the credits taken."""
    if extra <= 0:
        return 0
    if txn.org_id:
        table, key = Organization, txn.org_id
    else:
        table, key = User, txn.user_id
    # Lock the payer's row, so two runs finishing at once can't both take the
    # same credits; take what is there, up to *extra*.
    left = (await db.execute(select(table.credits).where(table.id == key).with_for_update())).scalar()
    taken = min(extra, max(0, int(left or 0)))
    if taken < extra:
        logger.warning("credits_over_short run=%s extra=%d taken=%d", run_id, extra, taken)
    if taken == 0:
        return 0
    after = (await db.execute(
        update(table).where(table.id == key).values(credits=table.credits - taken).returning(table.credits)
    )).scalar_one()
    db.add(CreditTransaction(
        user_id=txn.user_id, org_id=txn.org_id, type="deduction", amount=-taken, balance_after=int(after),
        description=f"Run went past its {base} credits: ${cost:.2f} of model use",
        run_id=run_id, reference_id=f"{run_id}:over",
    ))
    logger.info("credits_over run=%s extra=%d taken=%d balance=%d", run_id, extra, taken, after)
    return taken
