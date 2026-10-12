"""Postgres checkpointer of workflow graphs (core/workflow_graph.py).

LangGraph's saver speaks psycopg 3, so it has its own small pool beside the
SQLAlchemy/asyncpg engine — one per worker process, made on the worker's event
loop on first use (workers/loop.py), like the engine in workers/tasks.py.

Its tables (checkpoints, checkpoint_blobs, checkpoint_writes,
checkpoint_migrations) are created and migrated by the saver itself the first
time a process uses it; Alembic ignores them (alembic/env.py).
"""

from __future__ import annotations

import asyncio
import logging
import re

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.config import get_settings

logger = logging.getLogger(__name__)

_pool: AsyncConnectionPool | None = None
_pool_lock: asyncio.Lock | None = None
_bound_loop_id: int | None = None
_SETUP_ATTEMPTS = 3


def dsn() -> str:
    """The checkpoint database as a libpq URL (DATABASE_URL names a SQLAlchemy driver)."""
    settings = get_settings()
    url = settings.WORKFLOW_CHECKPOINT_DATABASE_URL or settings.DATABASE_URL
    return re.sub(r"^postgres(?:ql)?(?:\+\w+)?://", "postgresql://", url)


async def _setup(pool: AsyncConnectionPool) -> None:
    # Several processes may start together: the saver's CREATE … IF NOT EXISTS
    # and its version rows can collide once, then the next pass finds them done.
    for attempt in range(1, _SETUP_ATTEMPTS + 1):
        try:
            await AsyncPostgresSaver(pool).setup()
            return
        except Exception:
            if attempt == _SETUP_ATTEMPTS:
                raise
            logger.info("checkpoint_setup_retry attempt=%d", attempt, exc_info=True)
            await asyncio.sleep(0.5 * attempt)


async def get_saver() -> AsyncPostgresSaver:
    """The saver on this process's pool (rebuilt if the event loop changed)."""
    global _pool, _pool_lock, _bound_loop_id
    loop_id = id(asyncio.get_running_loop())
    if _bound_loop_id != loop_id:
        _pool, _pool_lock, _bound_loop_id = None, asyncio.Lock(), loop_id
    assert _pool_lock is not None
    # Workflows starting together on a fresh process must share one pool.
    async with _pool_lock:
        if _pool is None:
            pool = AsyncConnectionPool(
                dsn(), min_size=0, max_size=get_settings().WORKFLOW_CHECKPOINT_POOL_SIZE, open=False,
                # prepare_threshold=None: no server-side prepared statements, so the
                # pool also works behind PgBouncer in transaction mode.
                kwargs={"autocommit": True, "prepare_threshold": None, "row_factory": dict_row},
            )
            await pool.open()
            try:
                await _setup(pool)
            except BaseException:
                await pool.close()
                raise
            _pool = pool
            logger.info("checkpoint_pool_ready max_size=%d", pool.max_size)
    return AsyncPostgresSaver(_pool)


async def finished_threads(older_than_days: int, limit: int = 500) -> list[str]:
    """Checkpoint threads no longer needed: the run they belong to (a run of a
    multi-step agent, or a workflow run) ended more than *older_than_days*
    ago, or no longer exists."""
    await get_saver()
    assert _pool is not None
    async with _pool.connection() as conn:
        rows = await (await conn.execute(
            """
            SELECT t.thread_id FROM (SELECT DISTINCT thread_id FROM checkpoints) t
            LEFT JOIN workflow_runs w ON w.id = t.thread_id
            LEFT JOIN runs r ON r.id = t.thread_id
            WHERE (w.id IS NULL AND r.id IS NULL)
               OR (w.status IN ('success', 'error', 'timeout')
                   AND w.completed_at < now() - make_interval(days => %s))
               OR (r.status IN ('success', 'error', 'timeout')
                   AND r.completed_at < now() - make_interval(days => %s))
            LIMIT %s
            """,
            (older_than_days, older_than_days, limit),
        )).fetchall()
    return [row["thread_id"] for row in rows]
