"""One model call: streamed when someone is following the run, retried on a
transient provider error, and timed (time to first token, core/run_timing.py)."""
import asyncio
import logging
import time
from collections.abc import Awaitable, Callable

from app.core import llm_router, run_timing
from app.core.providers import LLMResponse
from app.tools.base import Tool

logger = logging.getLogger(__name__)


# Waits before retrying a main LLM call after a transient provider error.
_LLM_RETRY_DELAYS = (5, 15, 30, 45)  # > the 60 s window of per-minute quotas


async def _call_with_streaming(
    model: str,
    system_prompt: str,
    messages: list[dict],
    tools: list[Tool] | None,
    api_key: str | None,
    emit: Callable[[str, dict], Awaitable[None]] | None,
    step_num: int,
    max_tokens: int = 4096,
    output_schema: dict | None = None,
) -> LLMResponse:
    """Call LLM with streaming if emit is available, otherwise fallback to regular call.

    A transient provider error (rate limit, overload, network, open circuit)
    that happens before any text was streamed is retried a few times — a run
    that just spent its quota on a deep_research child would otherwise fail
    on its next step. Errors after text started streaming are not retried
    (the user would see the answer twice).
    """
    from app.core.circuit_breaker import CircuitOpenError
    from app.core.embeddings import is_retryable

    for attempt in range(len(_LLM_RETRY_DELAYS) + 1):
        streamed = False
        t_call = time.perf_counter()
        try:
            if emit:
                holder: list[LLMResponse] = []
                async for event in llm_router.stream_llm(
                    model=model,
                    system_prompt=system_prompt,
                    messages=messages,
                    tools=tools,
                    max_tokens=max_tokens,
                    api_key=api_key,
                    response_holder=holder,
                    output_schema=output_schema,
                ):
                    if event.type == "text_delta":
                        if not streamed:
                            _first_output(t_call, "stream")
                        streamed = True
                        await emit("text_delta", {"step": step_num, "chunk": event.text})
                if not streamed:
                    _tool_step(t_call)  # a tool call (or an empty answer): no text for the user yet
                return holder[0]

            response = await llm_router.call_llm(
                model=model,
                system_prompt=system_prompt,
                messages=messages,
                tools=tools,
                max_tokens=max_tokens,
                api_key=api_key,
                output_schema=output_schema,
            )
            _first_output(t_call, "response")
            return response
        except Exception as exc:
            transient = isinstance(exc, CircuitOpenError) or is_retryable(exc)
            if streamed or not transient or attempt == len(_LLM_RETRY_DELAYS):
                raise
            delay = max(_LLM_RETRY_DELAYS[attempt], getattr(exc, "retry_after", 0) or 0)
            logger.info("llm_retry model=%s step=%d attempt=%d delay=%.0fs err=%s",
                        model, step_num, attempt + 1, delay, type(exc).__name__)
            await asyncio.sleep(delay)
    raise RuntimeError("unreachable")  # pragma: no cover


def _first_output(t_call: float, mode: str) -> None:
    """The first text the user sees (time to first token). Steps before it
    that only called tools are reported together as the `tool_steps` phase."""
    timer = run_timing.current()
    if timer is not None and not timer.reported:
        if timer.tool_steps_from is not None:
            timer.add("tool_steps", t_call - timer.tool_steps_from)
            mode = f"{mode}_after_tools"
        timer.add("llm_first_token", time.perf_counter() - t_call)
        timer.first_token(mode)


def _tool_step(t_call: float) -> None:
    timer = run_timing.current()
    if timer is not None and not timer.reported and timer.tool_steps_from is None:
        timer.tool_steps_from = t_call
