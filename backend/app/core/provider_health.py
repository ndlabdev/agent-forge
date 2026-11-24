"""Providers whose platform quota is used up (docs/CORE_CAPABILITIES_ANALYSIS.md C3).

When a run on the platform's key fails because the provider's quota or credit
is gone, every run routed there would fail the same way until someone tops it
up. The provider is marked out for a while; "auto" routing (llm_router.
select_model) then picks a model of another provider, and an agent pinned to
a model keeps it. A run on someone's own key (BYOK) never marks anything —
their quota is theirs — and isn't routed away from their provider.
"""

from __future__ import annotations

import logging

from redis.asyncio import Redis

logger = logging.getLogger(__name__)

# Long enough not to fail run after run; short enough to notice a top-up soon
# (the next run after it tries the provider again).
OUT_SECONDS = 900
_KEY = "llm:provider_out:{}"
_MODEL_KEY = "llm:model_out:{}"
PROVIDERS = ("anthropic", "openai", "google")


async def mark_out(redis: Redis, provider: str, seconds: int = OUT_SECONDS) -> None:
    try:
        await redis.set(_KEY.format(provider), "1", ex=seconds)
        logger.warning("provider_marked_out provider=%s seconds=%d", provider, seconds)
    except Exception:
        logger.warning("provider_mark_out_failed provider=%s", provider, exc_info=True)


async def out_providers(redis: Redis) -> frozenset[str]:
    """The providers marked out now; none when Redis can't say (routing as usual)."""
    try:
        flags = await redis.mget([_KEY.format(p) for p in PROVIDERS])
    except Exception:
        logger.warning("provider_health_unavailable", exc_info=True)
        return frozenset()
    return frozenset(p for p, flag in zip(PROVIDERS, flags) if flag)


async def mark_model_out(redis: Redis, model: str, seconds: int = OUT_SECONDS) -> None:
    """One model's quota is gone (Google counts quota per model): the
    provider's other models still run."""
    try:
        await redis.set(_MODEL_KEY.format(model), "1", ex=seconds)
        logger.warning("model_marked_out model=%s seconds=%d", model, seconds)
    except Exception:
        logger.warning("model_mark_out_failed model=%s", model, exc_info=True)


async def out_models(redis: Redis, models: list[str]) -> frozenset[str]:
    """Which of *models* are marked out now; none when Redis can't say."""
    if not models:
        return frozenset()
    try:
        flags = await redis.mget([_MODEL_KEY.format(m) for m in models])
    except Exception:
        logger.warning("provider_health_unavailable", exc_info=True)
        return frozenset()
    return frozenset(m for m, flag in zip(models, flags) if flag)
