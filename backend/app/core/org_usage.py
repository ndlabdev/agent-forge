"""What an organization's credits went on — by person, by agent, by day
(docs/ORG_PLAN.md O4, §7.4 A): its owner and admins see everyone's; anyone
else in it, their own.

From credit_transactions, as the app writes them:
- deduction, usage (older rows): spent;
- reservation: held for a run not finished yet — spent until it is returned;
- refund with a negative amount: a reservation given back (a failed run): nothing spent;
- refund with a positive amount: credits given back (an image cheaper than held): taken off;
- subscription, purchase, adjustment: credits added, not spending.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.credit_transaction import CreditTransaction as T
from app.models.run import Run
from app.models.user import User

SPENT_TYPES = ("deduction", "usage", "reservation")

# The transactions that are spending (or give some back) — the one rule …
counts = or_(T.type.in_(SPENT_TYPES), and_(T.type == "refund", T.amount > 0))
# … and what each of them spent (a refund given back: negative).
spent = -T.amount


async def usage(db: AsyncSession, org_id: str, days: int, only_user: str | None) -> dict:
    """The organization's spending over the last *days*: in all, by person,
    by agent (through the run each was for), and by day. *only_user*: one
    person's, for someone who sees only their own."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    where = [T.org_id == org_id, T.created_at >= since, counts]
    if only_user:
        where.append(T.user_id == only_user)

    total = (await db.execute(select(func.coalesce(func.sum(spent), 0)).where(*where))).scalar_one()
    by_person = (await db.execute(
        select(T.user_id, User.name, User.email, func.sum(spent).label("credits"), func.count().label("charges"))
        .outerjoin(User, User.id == T.user_id).where(*where)
        .group_by(T.user_id, User.name, User.email).order_by(func.sum(spent).desc()).limit(200))).all()
    by_agent = (await db.execute(
        select(Run.agent_id, Agent.name, func.sum(spent).label("credits"), func.count().label("charges"))
        .select_from(T).outerjoin(Run, Run.id == T.run_id).outerjoin(Agent, Agent.id == Run.agent_id).where(*where)
        .group_by(Run.agent_id, Agent.name).order_by(func.sum(spent).desc()).limit(200))).all()
    day = func.date_trunc("day", T.created_at)
    by_day = (await db.execute(
        select(day.label("day"), func.sum(spent).label("credits")).where(*where).group_by(day).order_by(day))).all()
    return {
        "days": days,
        "total": int(total or 0),
        "by_person": [{"user_id": r.user_id, "name": r.name, "email": r.email, "credits": int(r.credits or 0),
                       "charges": r.charges} for r in by_person],
        "by_agent": [{"agent_id": r.agent_id, "name": r.name, "credits": int(r.credits or 0), "charges": r.charges}
                     for r in by_agent],
        "by_day": [{"day": r.day.date().isoformat(), "credits": int(r.credits or 0)} for r in by_day],
    }
