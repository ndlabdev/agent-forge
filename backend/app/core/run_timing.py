"""Where a run's time to first token goes.

A per-run timer, carried in a context variable, records how long each
startup phase takes — queue wait, loading, credit preflight, chat history,
tool setup, embedding, memory / example / knowledge recall, the prompt — and
the model's own time to its first token. When the first text is sent (or
the first answer arrives, without streaming) it is reported once — steps
before it that only called tools (e.g. search_knowledge) count as one
`tool_steps` phase and the mode becomes `stream_after_tools`: a
Prometheus histogram per phase plus `run_ttft_seconds`, and one log line

    run_ttft run=… ttft_ms=… phases=queue:12,load:8,…,llm_first_token:640

Phases that overlap (work started concurrently) are recorded as they ran,
so their sum can exceed the total.
"""

from __future__ import annotations

import contextvars
import logging
import time
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


class RunTimer:
    def __init__(self, run_id: str, created_at: datetime | None) -> None:
        self.run_id = run_id
        # The API inserted the run at created_at: TTFT is measured from there.
        now = time.time()
        start = created_at.timestamp() if isinstance(created_at, datetime) else now
        if isinstance(created_at, datetime) and created_at.tzinfo is None:
            start = created_at.replace(tzinfo=timezone.utc).timestamp()
        self.start = min(start, now)
        self.phases: dict[str, float] = {}
        self.reported = False
        # perf_counter() when the first step that only called tools started.
        self.tool_steps_from: float | None = None
        self.phases["queue"] = now - self.start

    def add(self, name: str, seconds: float) -> None:
        self.phases[name] = self.phases.get(name, 0.0) + max(seconds, 0.0)

    def first_token(self, mode: str = "stream") -> float | None:
        if self.reported:
            return None
        self.reported = True
        ttft = time.time() - self.start
        try:
            from app.core.metrics import run_startup_phase_seconds, run_ttft_seconds
            run_ttft_seconds.labels(mode).observe(ttft)
            for name, secs in self.phases.items():
                run_startup_phase_seconds.labels(name).observe(secs)
        except Exception:  # metrics never break a run
            pass
        logger.info("run_ttft run=%s ttft_ms=%d mode=%s phases=%s", self.run_id, ttft * 1000, mode,
                    ",".join(f"{k}:{v * 1000:.0f}" for k, v in self.phases.items()))
        return ttft


_current: contextvars.ContextVar[RunTimer | None] = contextvars.ContextVar("run_timer", default=None)


def start(run: Any) -> RunTimer:
    timer = RunTimer(run.id, getattr(run, "created_at", None))
    _current.set(timer)
    return timer


def current() -> RunTimer | None:
    return _current.get()


@contextmanager
def phase(name: str):
    timer = _current.get()
    t0 = time.perf_counter()
    try:
        yield
    finally:
        if timer is not None and not timer.reported:
            timer.add(name, time.perf_counter() - t0)


@asynccontextmanager
async def aphase(name: str):
    with phase(name):
        yield


def first_token(mode: str = "stream") -> None:
    timer = _current.get()
    if timer is not None:
        timer.first_token(mode)
