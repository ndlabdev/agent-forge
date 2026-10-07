"""Who pays for an image, and whether it may be generated at all.

Image generation is paid per image by whoever owns the provider key:

- **BYOK** — the user has their own OpenAI and/or Google key (Settings → API
  keys): images use only those keys. No credits, no daily cap; the provider
  bills the user.
- **Platform keys** — credits are charged per image (by quality), from the
  org pool for org agents, otherwise from the user; a daily cap per plan
  limits exposure; `high` quality is reserved for the plans in
  IMAGE_GEN_HIGH_QUALITY_TIERS (others get `medium`).

Credits are taken *before* generating (atomic `credits >= cost` update) and
the part for images that were not produced is refunded in `settle()`. They
are not refunded if the run fails later — the images were generated and paid
for. Counts use a Redis counter per user per UTC day.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update

from app.config import get_settings

logger = logging.getLogger(__name__)

_COUNTER_TTL = timedelta(days=2)


class ImageQuotaError(Exception):
    """The image can't be generated for billing reasons (plan, cap, credits)."""


@dataclass
class ImageAuthorization:
    n: int
    quality: str
    # provider → API key; empty = platform keys
    byok_keys: dict[str, str] = field(default_factory=dict)
    credits_per_image: int = 0
    credits_charged: int = 0
    tier: str = "free"
    note: str | None = None  # e.g. quality downgraded by plan
    # internal: what to undo in settle()
    _user_id: str = ""
    _org_id: str | None = None
    _counter_key: str | None = None
    _txn_reference: str | None = None
    _run_id: str | None = None

    @property
    def byok(self) -> bool:
        return bool(self.byok_keys)


def credits_for(quality: str, provider: str | None = None) -> int:
    """Credits per image. Gemini ignores quality, so it's billed as standard."""
    s = get_settings()
    if provider == "google":
        return s.IMAGE_GEN_CREDITS_STANDARD
    return {"low": s.IMAGE_GEN_CREDITS_LOW, "high": s.IMAGE_GEN_CREDITS_HIGH}.get(
        quality, s.IMAGE_GEN_CREDITS_STANDARD,
    )


def daily_limit(tier: str) -> int:
    s = get_settings()
    return {
        "free": s.IMAGE_GEN_DAILY_LIMIT_FREE,
        "pro": s.IMAGE_GEN_DAILY_LIMIT_PRO,
        "business": s.IMAGE_GEN_DAILY_LIMIT_BUSINESS,
    }.get(tier, s.IMAGE_GEN_DAILY_LIMIT_FREE)


def _high_quality_allowed(tier: str) -> bool:
    allowed = {t.strip() for t in get_settings().IMAGE_GEN_HIGH_QUALITY_TIERS.split(",") if t.strip()}
    return tier in allowed


async def _redis():
    """A short-lived connection: tools run inside Celery tasks that each own
    an event loop, so a process-wide client can't be reused safely."""
    import redis.asyncio as aioredis
    return aioredis.from_url(get_settings().REDIS_URL, decode_responses=True)


def _counter_key(user_id: str) -> str:
    return f"imggen:{user_id}:{datetime.now(timezone.utc):%Y%m%d}"


async def _byok_keys(db, user_id: str) -> dict[str, str]:
    from app.models.user_api_key import UserApiKey
    from app.utils.crypto import decrypt_api_key_async

    rows = (
        await db.execute(
            select(UserApiKey.provider, UserApiKey.encrypted_key).where(
                UserApiKey.user_id == user_id,
                UserApiKey.provider.in_(("openai", "google")),
                UserApiKey.is_active.is_(True),
            )
        )
    ).all()
    keys: dict[str, str] = {}
    for provider, encrypted in rows:
        try:
            keys[provider] = await decrypt_api_key_async(encrypted)
        except Exception:
            logger.warning("image_byok_decrypt_failed user=%s provider=%s", user_id, provider)
    return keys


async def authorize(run_id: str, user_id: str, n: int, quality: str) -> ImageAuthorization:
    """Decide who pays for *n* images and reserve credits / daily quota.
    Raises ImageQuotaError with a user-facing message when not allowed."""
    from app.core.database import AsyncSessionFactory
    from app.models.agent import Agent
    from app.models.organization import Organization
    from app.models.run import Run
    from app.models.user import User

    async with AsyncSessionFactory() as db:
        byok = await _byok_keys(db, user_id)
        if byok:
            return ImageAuthorization(n=n, quality=quality, byok_keys=byok, _user_id=user_id)

        user_tier, org_id, org_tier = (
            await db.execute(
                select(User.tier, Organization.id, Organization.tier)
                .select_from(Run)
                .join(User, User.id == Run.user_id)
                .outerjoin(Agent, Agent.id == Run.agent_id)
                .outerjoin(
                    Organization,
                    (Organization.id == Agent.org_id) & Organization.is_active.is_(True),
                )
                .where(Run.id == run_id, Run.user_id == user_id)
            )
        ).one()
        tier = org_tier or user_tier
        auth = ImageAuthorization(n=n, quality=quality, tier=tier, _user_id=user_id, _org_id=org_id, _run_id=run_id)

        cap = daily_limit(tier)
        if cap <= 0:
            raise ImageQuotaError(
                f"Image generation isn't included in the {tier.capitalize()} plan. Upgrade the plan, "
                "or add your own OpenAI or Google API key (Settings → API keys) to generate images."
            )
        if quality == "high" and not _high_quality_allowed(tier):
            auth.quality = "medium"
            auth.note = f"high quality isn't available on the {tier.capitalize()} plan — used medium"

        # Daily cap: reserve n (or what's left of today's allowance).
        redis = await _redis()
        try:
            key = _counter_key(user_id)
            used = await redis.incrby(key, n)
            await redis.expire(key, _COUNTER_TTL)
            over = used - cap
            if over >= n:
                await redis.decrby(key, n)
                raise ImageQuotaError(
                    f"Daily image limit reached ({cap} per day on the {tier.capitalize()} plan). "
                    "It resets at 00:00 UTC — or add your own OpenAI/Google API key for unlimited images."
                )
            if over > 0:
                await redis.decrby(key, over)
                auth.n = n - over
            auth._counter_key = key
        finally:
            await redis.aclose()

        # Credits: charged up front, the unused part refunded in settle().
        auth.credits_per_image = credits_for(auth.quality)
        cost = auth.credits_per_image * auth.n
        pool = Organization if org_id else User
        pool_id = org_id or user_id
        row = (
            await db.execute(
                update(pool).where(pool.id == pool_id, pool.credits >= cost)
                .values(credits=pool.credits - cost).returning(pool.credits)
            )
        ).fetchone()
        if row is None:
            await _release_counter(auth, auth.n)
            raise ImageQuotaError(
                f"Not enough credits: {auth.n} image(s) at {auth.quality} quality need {cost} credits."
            )
        from app.models.credit_transaction import CreditTransaction
        auth._txn_reference = f"image:{uuid.uuid4().hex}"
        db.add(CreditTransaction(
            user_id=user_id, org_id=org_id, type="deduction", amount=-cost, balance_after=row[0],
            description=f"Image generation ×{auth.n} ({auth.quality})",
            run_id=run_id, reference_id=auth._txn_reference,
        ))
        await db.commit()
        auth.credits_charged = cost
        return auth


async def _release_counter(auth: ImageAuthorization, count: int) -> None:
    if not auth._counter_key or count <= 0:
        return
    redis = await _redis()
    try:
        await redis.decrby(auth._counter_key, count)
    finally:
        await redis.aclose()


async def settle(auth: ImageAuthorization, produced: int, provider: str | None) -> int:
    """Refund what wasn't used — images not produced, or the difference when
    the provider bills a lower rate. Returns the credits finally charged."""
    if auth.byok or auth.credits_charged == 0:
        return 0
    final = credits_for(auth.quality, provider) * produced
    refund = auth.credits_charged - final
    await _release_counter(auth, auth.n - produced)
    if refund <= 0:
        return auth.credits_charged

    from app.core.database import AsyncSessionFactory
    from app.models.credit_transaction import CreditTransaction
    from app.models.organization import Organization
    from app.models.user import User

    pool = Organization if auth._org_id else User
    pool_id = auth._org_id or auth._user_id
    try:
        async with AsyncSessionFactory() as db:
            balance = (
                await db.execute(
                    update(pool).where(pool.id == pool_id)
                    .values(credits=pool.credits + refund).returning(pool.credits)
                )
            ).scalar_one()
            db.add(CreditTransaction(
                user_id=auth._user_id, org_id=auth._org_id, type="refund", amount=refund,
                balance_after=balance, description=f"Image generation refund ({produced}/{auth.n} produced)",
                run_id=auth._run_id, reference_id=f"{auth._txn_reference}:refund",
            ))
            await db.commit()
    except Exception:
        logger.error("image_credit_refund_failed user=%s amount=%d", auth._user_id, refund, exc_info=True)
        return auth.credits_charged
    auth.credits_charged = final
    return final
