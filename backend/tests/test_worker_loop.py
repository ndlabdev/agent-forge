"""Shared worker event loop, fake LLM gating, and the engine's early release
of its read transaction."""

from __future__ import annotations

import asyncio
import threading
import time
from types import SimpleNamespace

import pytest

from app.workers import loop as wl


def test_tasks_from_many_threads_run_concurrently_on_one_loop():
    loops: set[int] = set()

    async def job():
        loops.add(id(asyncio.get_running_loop()))
        await asyncio.sleep(0.3)
        return "ok"

    results: list[str] = []
    threads = [threading.Thread(target=lambda: results.append(wl.run_async(job(), timeout=5))) for _ in range(10)]
    t0 = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    elapsed = time.perf_counter() - t0
    assert results == ["ok"] * 10
    assert len(loops) == 1                 # one loop for every task
    assert elapsed < 1.5, elapsed          # concurrent (10 × 0.3 s sequential would be 3 s)


def test_loop_objects_survive_across_tasks():
    """The bug of asyncio.run() per task: a client bound to the first task's
    loop failed on the next one. Here the loop is the same."""
    state = {}

    async def first():
        state["lock"] = asyncio.Lock()  # bound to the running loop on first use
        async with state["lock"]:
            return 1

    async def second():
        async with state["lock"]:
            return 2

    assert wl.run_async(first(), timeout=5) == 1
    assert wl.run_async(second(), timeout=5) == 2


def test_timeout_cancels_the_coroutine():
    cancelled = threading.Event()

    async def slow():
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    with pytest.raises(TimeoutError):
        wl.run_async(slow(), timeout=0.2)
    assert cancelled.wait(2)


def test_fake_llm_is_unreachable_unless_enabled(monkeypatch):
    from app.config import get_settings
    from app.core import llm_router
    from app.core import providers
    settings = get_settings()
    monkeypatch.setattr(settings, "FAKE_LLM_ENABLED", False)
    providers._adapters.pop("fake", None)
    with pytest.raises(ValueError):
        llm_router.get_provider("loadtest-fake")
    with pytest.raises(ValueError):
        providers.get_adapter("fake")
    assert llm_router.select_model("pro", "loadtest-fake", "x") != "loadtest-fake"
    monkeypatch.setattr(settings, "FAKE_LLM_ENABLED", True)
    assert llm_router.get_provider("loadtest-fake") == "fake"
    assert llm_router.select_model("pro", "loadtest-fake", "x") == "loadtest-fake"
    providers._adapters.pop("fake", None)


class _Session:
    def __init__(self, in_tx=True, dirty=()):
        self._in_tx, self.new, self.dirty, self.deleted = in_tx, set(dirty), set(), set()
        self.commits = 0

    def in_transaction(self):
        return self._in_tx

    async def commit(self):
        self.commits += 1


@pytest.mark.asyncio
async def test_engine_releases_a_clean_read_transaction_only():
    from app.core.engine.core import _release_read_transaction
    clean, dirty, idle = _Session(), _Session(dirty={"run"}), _Session(in_tx=False)
    for s in (clean, dirty, idle):
        await _release_read_transaction(s)
    assert (clean.commits, dirty.commits, idle.commits) == (1, 0, 0)
    await _release_read_transaction(SimpleNamespace())  # test doubles without a session API
