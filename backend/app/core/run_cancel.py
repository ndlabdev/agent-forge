"""Stopping a run (POST /runs/{id}/cancel, docs/DEVELOPERS_PLAN.md G1).

A run that hasn't started, or waits for a person's approval, is stopped at
once (the API does it). A run that is working is stopped between two of its
steps: the API leaves a flag in Redis; the engine looks for it before each
step — its own, or its parent's (a step of a multi-step agent, a delegated
run) — and ends the run as cancelled. A step under way finishes first: nothing
is cut off half-way through a tool or a database write. A run stopped after
it began working is charged (the model was called); one stopped before is not.
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

FLAG_SECONDS = 3600  # longer than any run may work


class RunCancelled(Exception):
    """Someone stopped the run; it ends as cancelled after the step it was on.
    *worked*: it had done some of its work (called the model) — it is charged
    then, as a finished run is; stopped before that, it costs nothing."""

    def __init__(self, worked: bool = True) -> None:
        super().__init__("Stopped")
        self.worked = worked


def _key(run_id: str) -> str:
    return f"run:cancel:{run_id}"


async def request(run_id: str) -> None:
    from app.core.redis_client import get_redis
    redis = await get_redis()
    await redis.set(_key(run_id), "1", ex=FLAG_SECONDS)


async def requested(run_id: str, parent_run_id: str | None = None) -> bool:
    """Whether someone asked to stop this run (or the run it is part of).
    Redis being away never stops a run."""
    try:
        from app.core.redis_client import get_redis
        redis = await get_redis()
        keys = [_key(run_id)] + ([_key(parent_run_id)] if parent_run_id else [])
        return bool(await redis.exists(*keys))
    except Exception:
        logger.warning("run_cancel_check_failed run=%s", run_id, exc_info=True)
        return False
