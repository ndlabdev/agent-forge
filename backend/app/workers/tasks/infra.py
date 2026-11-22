"""Process-wide connections the tasks share: the database session factory and the
Redis client (both bound to the worker's event loop), publishing run events,
and the clock.

Reached as `infra.<name>` everywhere, so a test replaces one of them in one place.
"""
import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone

import redis.asyncio as aioredis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import get_settings
from app.core import run_events

settings = get_settings()


# Per-loop engine — tasks run on the process's shared loop (workers/loop.py),
# so the engine is built once per process — and rebuilt only if the loop changes, to avoid
# "Future attached to a different loop" errors.
_engine = None


_session_factory = None


_bound_loop_id: int | None = None


_redis_conn: aioredis.Redis | None = None


_redis_bound_loop_id: int | None = None


async def _get_redis() -> aioredis.Redis:
    """Return a Redis connection bound to the current event loop.

    Same loop-rebinding rationale as _get_session_factory: aioredis sockets
    register protocol callbacks on the creating loop and crash when reused
    on a fresh loop. Abandon the old client — GC closes the socket.
    """
    global _redis_conn, _redis_bound_loop_id
    loop_id = id(asyncio.get_running_loop())
    if _redis_bound_loop_id != loop_id:
        _redis_conn = None
        _redis_bound_loop_id = None
    if _redis_conn is None:
        url = settings.REDIS_PUBSUB_URL or settings.REDIS_URL
        _redis_conn = aioredis.Redis.from_url(url, decode_responses=True)
        _redis_bound_loop_id = loop_id
    return _redis_conn


def _get_session_factory() -> async_sessionmaker:
    """Return an async_sessionmaker bound to the current event loop.

    Tasks run on one long-lived loop per process (workers/loop.py), so this
    builds the engine once per process. It still rebuilds when the loop
    changes (a loop that died, tests): engines and their asyncpg protocols
    are loop-bound, and reusing them on another loop fails with "Future
    attached to a different loop" / "Event loop is closed". The pool keeps
    connections between tasks (NullPool behind PgBouncer).
    """
    global _engine, _session_factory, _bound_loop_id
    current_loop_id = id(asyncio.get_running_loop())

    if _bound_loop_id != current_loop_id:
        _engine = None
        _session_factory = None
        _bound_loop_id = None

    if _session_factory is None:
        from sqlalchemy.pool import NullPool
        _engine = create_async_engine(
            settings.DATABASE_URL,
            **({"poolclass": NullPool} if settings.PGBOUNCER_ENABLED else {
                # One loop per process now: connections are reused across
                # tasks instead of a new (SSL + SCRAM) connection per session.
                "pool_size": settings.WORKER_DB_POOL_SIZE,
                "max_overflow": settings.WORKER_DB_MAX_OVERFLOW,
                "pool_pre_ping": True,
                "pool_recycle": 1800,
                "pool_timeout": 30,
            }),
        )
        _session_factory = async_sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)
        _bound_loop_id = current_loop_id

    return _session_factory


async def _publish(conn: aioredis.Redis, channel: str, event: str, data: dict) -> None:
    # run:* channels are numbered and logged so a late WebSocket replays them (core/run_events.py).
    await run_events.publish(conn, channel, event, data)


def _make_emit(conn: aioredis.Redis, run_id: str) -> Callable[[str, dict], Awaitable[None]]:
    async def emit(event: str, data: dict) -> None:
        await _publish(conn, f"run:{run_id}", event, data)
    return emit


def _now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)
