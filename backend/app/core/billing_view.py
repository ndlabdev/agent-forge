"""What Settings › Plan & credits shows (docs/BILLING_PLAN.md S4, S5): a
space's balance, plan, spending and credit activity — yours, or the
organization's you work in.

Spending follows core/org_usage's rule (the one Analytics and the Dashboard
use): deduction, usage and a reservation still held are spent; a refund with a
negative amount is a reservation given back (a failed run: nothing spent); a
refund with a positive amount gives credits back. Credits added are topup
(a pack bought), subscription (a plan's monthly credits) and adjustment (an
admin's, either sign).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.org_usage import SPENT_TYPES, counts, spent
from app.models.agent import Agent
from app.models.credit_transaction import CreditTransaction as T
from app.models.run import Run

ADDED_TYPES = ("topup", "subscription", "adjustment")
TOP_AGENTS = 5


def ledger_of(*, user_id: str | None, org_id: str | None) -> list:
    """The rows of one space: your own (none of an organization's), or an
    organization's — all of them, or one person's (*user_id* with *org_id*)."""
    if org_id:
        where = [T.org_id == org_id]
        if user_id:
            where.append(T.user_id == user_id)
        return where
    return [T.user_id == user_id, T.org_id.is_(None)]


async def spending(db: AsyncSession, where: list, *, now: datetime) -> dict:
    """Spent in the last 7 and 30 days, a day on average over 30, and where
    it went over 30: the agents spending most (through each charge's run), the
    rest summed. Charges without a run (evals, optimizations, images in chat)
    are their own line."""
    d7, d30 = now - timedelta(days=7), now - timedelta(days=30)
    row = (await db.execute(select(
        func.coalesce(func.sum(case((T.created_at >= d7, spent), else_=0)), 0),
        func.coalesce(func.sum(spent), 0),
    ).where(*where, counts, T.created_at >= d30))).one()
    by_agent = (await db.execute(
        select(Run.agent_id, Agent.name, func.sum(spent).label("credits"))
        .select_from(T).outerjoin(Run, Run.id == T.run_id).outerjoin(Agent, Agent.id == Run.agent_id)
        .where(*where, counts, T.created_at >= d30)
        .group_by(Run.agent_id, Agent.name).order_by(func.sum(spent).desc()))).all()
    with_run = [r for r in by_agent if r.agent_id]
    without_run = sum(int(r.credits or 0) for r in by_agent if not r.agent_id)
    top = with_run[:TOP_AGENTS]
    rest = sum(int(r.credits or 0) for r in with_run[TOP_AGENTS:])
    return {
        "last_7_days": int(row[0] or 0),
        "last_30_days": int(row[1] or 0),
        "per_day": round(int(row[1] or 0) / 30, 1),
        "by_agent": [{"agent_id": r.agent_id, "name": r.name, "credits": int(r.credits or 0)} for r in top],
        "other_agents": rest,
        "without_agent": without_run,
    }


def lasts_days(balance: int, per_day: float) -> int | None:
    """How many days the balance lasts at that pace (None: nothing spent)."""
    if per_day <= 0:
        return None
    return int(balance // per_day)


async def activity(db: AsyncSession, where: list, *, tz: str, before: date | None, days: int) -> dict:
    """Credit activity a day at a time, newest first, in *tz*: each day's
    spending as one line (how many charges, credits, failed runs given back)
    and every credit added on its own line (a pack, a plan's month, an admin's
    adjustment). *before*: the days before that one (paging)."""
    day = func.date(func.timezone(tz, T.created_at))
    day_where = [*where]
    if before:
        day_where.append(day < before)
    picked = [r[0] for r in (await db.execute(
        select(day.label("d")).where(*day_where).group_by(day).order_by(day.desc()).limit(days + 1))).all()]
    more = len(picked) > days
    picked = picked[:days]
    if not picked:
        return {"days": [], "next_before": None}

    in_days = [*where, day.in_(picked)]
    spend_rows = (await db.execute(
        select(day.label("d"),
               func.count().filter(T.type.in_(SPENT_TYPES)).label("charges"),
               func.coalesce(func.sum(spent).filter(counts), 0).label("credits"),
               func.count().filter(and_(T.type == "refund", T.amount < 0)).label("given_back"))
        .where(*in_days).group_by(day))).all()
    by_day = {r.d: {"day": r.d.isoformat(), "spent": int(r.credits or 0), "charges": int(r.charges or 0),
                    "given_back": int(r.given_back or 0), "added": []} for r in spend_rows}
    added = (await db.execute(
        select(T.id, T.type, T.amount, T.description, T.balance_after, T.created_at, day.label("d"))
        .where(*in_days, T.type.in_(ADDED_TYPES)).order_by(T.created_at.desc()))).all()
    for a in added:
        by_day[a.d]["added"].append({"id": a.id, "type": a.type, "amount": a.amount, "description": a.description,
                                     "balance_after": a.balance_after, "created_at": a.created_at})
    ends = await day_end_balances(db, where, tz=tz, days=picked)
    out = []
    for d in picked:
        entry = by_day.get(d) or {"day": d.isoformat(), "spent": 0, "charges": 0, "given_back": 0, "added": []}
        out.append({**entry, "balance_after": ends.get(d)})
    return {"days": out, "next_before": picked[-1].isoformat() if more else None}


async def day_end_balances(db: AsyncSession, where: list, *, tz: str, days: list[date]) -> dict[date, int]:
    """Each day's last balance (the balance_after of its newest row). A refund
    row keeps its reservation's time but is rewritten when the run ends, so it
    is not used to tell the order."""
    if not days:
        return {}
    day = func.date(func.timezone(tz, T.created_at))
    newest = (
        select(day.label("d"), T.balance_after, func.row_number().over(
            partition_by=day, order_by=(T.created_at.desc(), T.id.desc())).label("n"))
        .where(*where, day.in_(days), T.type != "refund")
    ).subquery()
    return {r.d: r.balance_after for r in (await db.execute(
        select(newest.c.d, newest.c.balance_after).where(newest.c.n == 1))).all()}


def plan_source(tier: str, subscription_id: str | None, status: str | None, live: frozenset) -> str:
    """Where a space's plan comes from: "stripe" (paid, still billing),
    "granted" (a paid tier with no live subscription: given by Heedpilot),
    or "free"."""
    if subscription_id and status in live:
        return "stripe"
    return "granted" if tier != "free" else "free"
