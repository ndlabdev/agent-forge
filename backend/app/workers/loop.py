"""One long-lived event loop per worker process, shared by all its tasks.

Celery tasks used to run `asyncio.run(...)`: a fresh loop per task. Every
loop-bound object — the SQLAlchemy engine, asyncpg connections, the Redis
clients of app.core.redis_client — then belonged to a dead loop on the next
task (the second task in a row failed with "Event loop is closed" on its
first Redis call), the worker rebuilt its engine each time, and a process
could only ever work on one run.

Here each process starts one loop in a daemon thread on first use (lazily, so
it's created after Celery forks its children) and tasks submit coroutines to
it. With the `threads` pool, N Celery threads wait on N coroutines that all
run concurrently on the one loop — agent runs mostly wait on LLM calls, so a
process serves many at once. With `prefork` it simply keeps one loop per
child.

Time limits: the threads pool has no Celery time limits, so the task's
soft_time_limit (or the global one) is enforced here — the coroutine is
cancelled and TimeoutError raised. Runs keep their own, shorter engine
deadlines; this is the backstop.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Coroutine
from concurrent.futures import TimeoutError as FutureTimeout
from typing import Any, TypeVar

logger = logging.getLogger(__name__)
T = TypeVar("T")

_loop: asyncio.AbstractEventLoop | None = None
_thread: threading.Thread | None = None
_lock = threading.Lock()


def _serve(loop: asyncio.AbstractEventLoop, ready: threading.Event) -> None:
    asyncio.set_event_loop(loop)
    loop.call_soon(ready.set)
    loop.run_forever()


def get_loop() -> asyncio.AbstractEventLoop:
    global _loop, _thread
    with _lock:
        if _loop is None or _loop.is_closed() or not (_thread and _thread.is_alive()):
            loop = asyncio.new_event_loop()
            ready = threading.Event()
            thread = threading.Thread(target=_serve, args=(loop, ready), name="worker-event-loop", daemon=True)
            thread.start()
            ready.wait(timeout=10)
            _loop, _thread = loop, thread
            logger.info("worker_event_loop_started")
        return _loop


def _time_limit() -> float | None:
    try:
        from celery import current_task
        limit = getattr(current_task, "soft_time_limit", None) if current_task else None
        if limit:
            return float(limit)
        from app.workers.celery_app import celery_app
        return float(celery_app.conf.task_soft_time_limit or 0) or None
    except Exception:
        return None


def run_async(coro: Coroutine[Any, Any, T], timeout: float | None = None) -> T:
    """Run *coro* on the process's shared loop and wait for its result.

    A soft time limit raised in this (Celery) thread — prefork — or the
    timeout — threads — cancels the coroutine instead of leaving it running.
    """
    loop = get_loop()
    if threading.current_thread() is _thread:  # pragma: no cover - misuse guard
        raise RuntimeError("run_async called from the worker loop itself; await the coroutine instead")
    future = asyncio.run_coroutine_threadsafe(coro, loop)
    try:
        return future.result(timeout=timeout if timeout is not None else _time_limit())
    except FutureTimeout:
        future.cancel()
        raise TimeoutError("Task exceeded its time limit") from None
    except BaseException:
        future.cancel()
        raise
