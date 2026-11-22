"""A run's credits: what its tools charged, and giving back a reservation
when the run doesn't finish.
"""
import logging

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.credit_transaction import CreditTransaction
from app.models.organization import Organization
from app.models.run import Run
from app.models.user import User

logger = logging.getLogger(__name__)


async def _refund_run_reservation(db: AsyncSession, run: Run) -> None:
    """Release the credit reservation held by *run*, if any (idempotent)."""
    txn = (
        await db.execute(
            select(CreditTransaction).where(
                CreditTransaction.run_id == run.id,
                CreditTransaction.type == "reservation",
            )
        )
    ).scalar_one_or_none()
    if not txn:
        return  # BYOK run, or already confirmed / refunded
    user = (await db.execute(select(User).where(User.id == run.user_id))).scalar_one_or_none()
    if not user:
        return
    org = None
    if txn.org_id:
        org = (
            await db.execute(select(Organization).where(Organization.id == txn.org_id))
        ).scalar_one_or_none()
    await _release_credits(db, txn, user, org, abs(int(txn.amount)), run.id)


def _tool_credits(steps: list[dict] | None) -> int:
    """Credits tools charged during the run (image generation), for display
    in run.credits_used — already deducted by the tool, not deducted here."""
    return sum(
        int((call.get("image_generation") or {}).get("credits") or 0)
        for step in steps or [] for call in step.get("tool_calls") or []
    )


async def _release_credits(
    db: AsyncSession,
    credit_txn: CreditTransaction | None,
    user: User,
    org: Organization | None,
    credit_cost: int,
    run_id: str,
) -> None:
    """Release reserved credits back to the user/org on task failure."""
    if not credit_txn or credit_cost <= 0:
        return

    # Idempotency guard — prevent double-refund (fast in-memory path).
    if credit_txn.type == "refund":
        return

    # Atomically claim the reservation→refund transition. This guards the
    # cross-session race where the stuck-run reaper and the original worker both
    # try to finalize the same run: only the session whose UPDATE matches the
    # still-"reservation" row proceeds to move the balance; the loser is a no-op.
    claim = await db.execute(
        update(CreditTransaction)
        .where(CreditTransaction.id == credit_txn.id, CreditTransaction.type == "reservation")
        .values(type="refund")
        .returning(CreditTransaction.id)
    )
    if claim.fetchone() is None:
        # Already deducted or refunded by another session — nothing to release.
        return

    # Refund credits
    if org and credit_txn.org_id:
        result = await db.execute(
            update(Organization)
            .where(Organization.id == org.id)
            .values(credits=Organization.credits + credit_cost)
            .returning(Organization.credits)
        )
        new_balance = result.scalar_one()
        logger.info("credits_released user=%s org=%s amount=%d balance=%d run=%s", user.id, org.id, credit_cost, new_balance, run_id)
    else:
        result = await db.execute(
            update(User)
            .where(User.id == user.id)
            .values(credits=User.credits + credit_cost)
            .returning(User.credits)
        )
        new_balance = result.scalar_one()
        logger.info("credits_released user=%s amount=%d balance=%d run=%s", user.id, credit_cost, new_balance, run_id)

    # Update the reservation transaction to a refund
    credit_txn.type = "refund"
    credit_txn.description = f"Refund (task failed): {credit_txn.description}"
    credit_txn.balance_after = new_balance
