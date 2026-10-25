"""Daily passage budget for knowledge-base processing (docs/KNOWLEDGE_BASES_UI_PLAN.md §11).

What processing costs is per passage — a helper-model call (its context) and an
embedding each, paid by the platform — so besides the hourly file limits, a
KB's space (its organization, or its owner) has a budget of passages processed
per UTC day, by its plan (KB_TIER_LIMITS["passages_per_day"]).

Reserved atomically when a document's passages are known (the worker, after
chunking); a document that would go over isn't processed and costs nothing.
Requests check the day isn't used up already. If Redis is unreachable the
budget isn't enforced (logged): processing shouldn't fail for it.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

# Reserve ARGV[1] passages under KEYS[1] if that stays within ARGV[2]; the key
# lives ARGV[3] seconds. Returns the new total, or -1 when it would go over.
_RESERVE = """
local used = tonumber(redis.call('GET', KEYS[1]) or '0')
local n = tonumber(ARGV[1])
if used + n > tonumber(ARGV[2]) then return -1 end
local total = redis.call('INCRBY', KEYS[1], n)
redis.call('EXPIRE', KEYS[1], tonumber(ARGV[3]))
return total
"""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def day_key(space: str, now: datetime | None = None) -> str:
    """The counter of *space* (an organization's id, or a user's) for today (UTC)."""
    return f"kb_passages:{space}:{(now or _now()).strftime('%Y-%m-%d')}"


def seconds_to_reset(now: datetime | None = None) -> int:
    now = now or _now()
    tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(int((tomorrow - now).total_seconds()), 1)


async def used_today(space: str) -> int:
    """Passages processed today for *space* (0 when Redis can't say)."""
    try:
        from app.core.redis_client import get_redis
        value = await (await get_redis()).get(day_key(space))
        return int(value or 0)
    except Exception as exc:  # noqa: BLE001 — the budget is best-effort
        logger.warning("kb_meter_read_failed space=%s err=%s", space, type(exc).__name__)
        return 0


async def reserve(space: str, passages: int, limit: int) -> bool:
    """Take *passages* from today's budget of *space*; False when they don't fit."""
    if passages <= 0:
        return True
    try:
        from app.core.redis_client import get_redis
        redis = await get_redis()
        total = await redis.eval(_RESERVE, 1, day_key(space), passages, limit, 2 * 24 * 3600)
        return int(total) >= 0
    except Exception as exc:  # noqa: BLE001 — the budget is best-effort
        logger.warning("kb_meter_reserve_failed space=%s n=%d err=%s", space, passages, type(exc).__name__)
        return True


async def space_and_limit(db, kb) -> tuple[str, int]:
    """Whose budget a KB's processing uses, and how big it is: an organization's
    KB its organization's plan; a personal one its owner's."""
    from sqlalchemy import select

    from app.models.organization import Organization
    from app.models.user import User
    from app.schemas.knowledge_base import KB_TIER_LIMITS
    if kb.org_id:
        tier = (await db.execute(select(Organization.tier).where(Organization.id == kb.org_id))).scalar_one_or_none()
        space = kb.org_id
    else:
        tier = (await db.execute(select(User.tier).where(User.id == kb.user_id))).scalar_one_or_none()
        space = kb.user_id
    limits = KB_TIER_LIMITS.get(tier or "free", KB_TIER_LIMITS["free"])
    return space, limits["passages_per_day"]
