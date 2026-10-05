"""LLM access for the research pipeline: two roles, bounded concurrency,
retries on rate limits, per-model usage and cost accounting.

- smart: the agent's model (and the user's BYOK key, if any) — brief,
  reflection, outline, writing.
- fast: RESEARCH_FAST_MODEL on the platform key — source selection and note
  extraction, which read the most text.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any

from app.config import get_settings

logger = logging.getLogger(__name__)

_MAX_ATTEMPTS = 7
# Research runs in the background, so a rate limit is waited out rather than
# failing the report; the pipeline's own deadline still bounds the total.
_BACKOFF_SECONDS = (4, 8, 15, 30, 30, 30)


@dataclass
class ModelUsage:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost: float = 0.0


@dataclass
class ResearchLLM:
    smart_model: str
    fast_model: str
    smart_api_key: str | None = None
    concurrency: int = 3
    usage: dict[str, ModelUsage] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._sem = asyncio.Semaphore(max(1, self.concurrency))
        # model → monotonic time before which nobody calls it. A rate limit
        # hit by one call pauses all of them: concurrent retries would keep
        # the quota exhausted and trip the provider circuit breaker.
        self._cooldown: dict[str, float] = {}
        # model → the quota error once its quota is used up: every later call
        # fails at once instead of waiting out a limit that lifts in hours.
        self._exhausted: dict[str, Exception] = {}

    async def _wait_cooldown(self, model: str) -> None:
        while (wait := self._cooldown.get(model, 0.0) - time.monotonic()) > 0:
            await asyncio.sleep(wait)

    @property
    def total_tokens(self) -> int:
        return sum(u.input_tokens + u.output_tokens for u in self.usage.values())

    @property
    def total_cost(self) -> float:
        return sum(u.cost for u in self.usage.values())

    async def complete(self, role: str, system: str, user: str, max_tokens: int = 2048) -> str:
        """Text completion; raises after retries are exhausted."""
        from app.core import llm_router
        from app.core.embeddings import is_retryable

        model = self.smart_model if role == "smart" else self.fast_model
        api_key = self.smart_api_key if role == "smart" else None
        from app.core.circuit_breaker import CircuitOpenError
        from app.core.providers.errors import QuotaExhaustedError, quota_exhausted

        last_exc: Exception | None = None
        for attempt in range(_MAX_ATTEMPTS):
            if model in self._exhausted:
                raise self._exhausted[model]
            await self._wait_cooldown(model)
            try:
                async with self._sem:
                    await self._wait_cooldown(model)
                    resp = await llm_router.call_llm(
                        model=model, system_prompt=system,
                        messages=[{"role": "user", "content": user}],
                        max_tokens=max_tokens, api_key=api_key,
                    )
                break
            except Exception as exc:
                last_exc = exc
                quota = quota_exhausted(exc)
                if quota:
                    self._exhausted[model] = QuotaExhaustedError(quota)
                    logger.warning("research_llm_quota_exhausted model=%s", model)
                    raise self._exhausted[model] from exc
                if isinstance(exc, CircuitOpenError):
                    delay = exc.retry_after + 1.0  # the provider breaker reopens after this
                elif is_retryable(exc):
                    delay = _BACKOFF_SECONDS[min(attempt, len(_BACKOFF_SECONDS) - 1)]
                else:
                    raise
                if attempt == _MAX_ATTEMPTS - 1:
                    raise
                self._cooldown[model] = max(self._cooldown.get(model, 0.0), time.monotonic() + delay)
                logger.info("research_llm_retry model=%s attempt=%d delay=%.0fs err=%s",
                            model, attempt + 1, delay, type(exc).__name__)
        else:  # pragma: no cover - loop always breaks or raises
            raise last_exc  # type: ignore[misc]

        u = self.usage.setdefault(model, ModelUsage())
        u.calls += 1
        u.input_tokens += resp.input_tokens or 0
        u.output_tokens += resp.output_tokens or 0
        u.cost += llm_router.estimate_cost(
            model, resp.input_tokens or 0, resp.output_tokens or 0,
            cache_read_tokens=resp.cache_read_tokens or 0, cache_write_tokens=resp.cache_write_tokens or 0,
        )
        return resp.text or ""

    async def json(self, role: str, system: str, user: str, max_tokens: int = 2048) -> Any:
        """Completion parsed as JSON (first object/array in the reply), or
        None when the model's reply isn't usable JSON."""
        text = await self.complete(role, system, user, max_tokens)
        return parse_json(text)


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


# A \u escape cut short by the model, e.g. "Vi ph\u1eaạm" (Gemini Flash-Lite
# sometimes mixes escapes with the raw Vietnamese character they stand for).
_BROKEN_ESCAPE = re.compile(r"\\u[0-9a-fA-F]{0,3}(?![0-9a-fA-F])")


def _loads(raw: str) -> Any:
    try:
        # strict=False: raw newlines / tabs inside strings are common in replies
        return json.loads(raw, strict=False)
    except (ValueError, TypeError):
        repaired = _BROKEN_ESCAPE.sub("", raw)
        if repaired == raw:
            raise
        return json.loads(repaired, strict=False)


def parse_json(text: str) -> Any:
    raw = (text or "").strip()
    fenced = _FENCE.search(raw)
    if fenced:
        raw = fenced.group(1).strip()
    for opener, closer in (("{", "}"), ("[", "]")):
        start, end = raw.find(opener), raw.rfind(closer)
        if start != -1 and end > start:
            try:
                return _loads(raw[start:end + 1])
            except (ValueError, TypeError):
                continue
    return None


def build(smart_model: str, smart_api_key: str | None) -> ResearchLLM:
    s = get_settings()
    return ResearchLLM(
        smart_model=smart_model, fast_model=s.RESEARCH_FAST_MODEL,
        smart_api_key=smart_api_key, concurrency=s.RESEARCH_LLM_CONCURRENCY,
    )
