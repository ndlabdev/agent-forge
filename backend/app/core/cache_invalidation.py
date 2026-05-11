"""Cross-process cache invalidation via Redis Pub/Sub.

Each application process (FastAPI worker, Celery worker, etc.) maintains its
own in-memory caches (e.g. `llm_router._cache`, `tools.registry._cache`).
When an admin endpoint mutates the underlying data, we need ALL processes to
drop their stale copies — not just the one handling the request.

This module provides:

1. `publish_invalidation(cache_name)` — fire a Redis pub/sub message that all
   subscribers will receive.
2. `start_invalidation_listener()` — call from app/worker startup to begin
   listening; on receipt of a known cache name, call its registered handler.

See PRODUCTION_AUDIT CRIT-REL-3.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

logger = logging.getLogger(__name__)

_INVALIDATE_CHANNEL = "cache:invalidate"

# Registered local-cache clear handlers, keyed by cache name.
_handlers: dict[str, Callable[[], None]] = {}

_listener_task: asyncio.Task | None = None


def register_cache_handler(name: str, clear_fn: Callable[[], None]) -> None:
    """Register a function that clears a local cache when `name` is invalidated.

    Safe to call multiple times — last registration wins.
    """
    _handlers[name] = clear_fn


async def publish_invalidation(cache_name: str) -> None:
    """Broadcast an invalidation message for the given cache.

    Called from admin endpoints after a write that affects cached data.
    Errors are logged and swallowed — invalidation is best-effort; the local
    cache will still expire on its own TTL as a fallback.
    """
    try:
        from app.core.redis_client import get_redis
        conn = await get_redis()
        await conn.publish(_INVALIDATE_CHANNEL, cache_name)
        logger.debug("cache_invalidation_published cache=%s", cache_name)
    except Exception:
        logger.exception("cache_invalidation_publish_failed cache=%s", cache_name)


async def _listen() -> None:
    """Background task: receive invalidation messages and dispatch to handlers."""
    from app.core.redis_client import get_pubsub_redis

    while True:
        try:
            redis = await get_pubsub_redis()
            async with redis.pubsub() as ps:
                await ps.subscribe(_INVALIDATE_CHANNEL)
                async for message in ps.listen():
                    if message["type"] != "message":
                        continue
                    raw = message["data"]
                    cache_name = raw.decode() if isinstance(raw, bytes) else str(raw)
                    handler = _handlers.get(cache_name)
                    if handler is None:
                        logger.debug("cache_invalidation_unknown name=%s", cache_name)
                        continue
                    try:
                        handler()
                        logger.info("cache_invalidated locally name=%s", cache_name)
                    except Exception:
                        logger.exception("cache_invalidation_handler_failed name=%s", cache_name)
        except asyncio.CancelledError:
            raise
        except Exception:
            # Reconnect on any failure with backoff
            logger.exception("cache_invalidation_listener_error reconnecting in 5s")
            await asyncio.sleep(5)


def start_invalidation_listener() -> None:
    """Spawn the listener task; call once at app/worker startup."""
    global _listener_task
    if _listener_task is not None and not _listener_task.done():
        return
    _listener_task = asyncio.create_task(_listen(), name="cache-invalidation-listener")


async def stop_invalidation_listener() -> None:
    """Cancel the listener task; call on graceful shutdown."""
    global _listener_task
    if _listener_task is None:
        return
    _listener_task.cancel()
    try:
        await _listener_task
    except (asyncio.CancelledError, Exception):
        pass
    _listener_task = None
