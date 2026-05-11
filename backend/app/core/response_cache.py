"""Lightweight JSON response cache backed by Redis.

For endpoints that compute expensive aggregates (analytics overview, public
counts, static catalogs) the result is cached for a short TTL keyed by the
request shape. See PRODUCTION_AUDIT DB-4, DB-5, DB-7, DB-8.

Usage:
    @router.get("/...")
    async def handler(...):
        cache_key = f"analytics:overview:{user.id}:{period}"
        cached = await cache_get(cache_key)
        if cached is not None:
            return cached
        result = expensive_compute(...)
        await cache_set(cache_key, result, ttl_seconds=60)
        return result
"""

from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)

_KEY_PREFIX = "rcache:"


async def cache_get(key: str) -> Any | None:
    """Return cached JSON value or None on miss/error. Never raises."""
    try:
        from app.core.redis_client import get_redis
        redis = await get_redis()
        raw = await redis.get(_KEY_PREFIX + key)
        if raw is None:
            return None
        return json.loads(raw)
    except Exception:
        logger.debug("response_cache_get_failed key=%s", key, exc_info=True)
        return None


async def cache_set(key: str, value: Any, ttl_seconds: int) -> None:
    """Store a JSON-serializable value for *ttl_seconds*. Never raises."""
    try:
        from app.core.redis_client import get_redis
        redis = await get_redis()
        await redis.set(_KEY_PREFIX + key, json.dumps(value, default=str), ex=ttl_seconds)
    except Exception:
        logger.debug("response_cache_set_failed key=%s", key, exc_info=True)


async def cache_invalidate(pattern: str) -> None:
    """Remove all keys matching the given pattern (glob). Used after writes.

    Pattern is matched as-is; callers usually prefix with the resource name,
    e.g. `templates:*`. Never raises.
    """
    try:
        from app.core.redis_client import get_redis
        redis = await get_redis()
        async for k in redis.scan_iter(match=_KEY_PREFIX + pattern, count=100):
            await redis.delete(k)
    except Exception:
        logger.debug("response_cache_invalidate_failed pattern=%s", pattern, exc_info=True)
