"""Tool calls of one model turn run at the same time when they can
(engine/tool_executor.py): parallel_safe tools together, bounded by
TOOL_CALL_CONCURRENCY; approvals, live sessions and lockable tools alone and
in order; results always in the calls' order.

The model, tools and DB are faked (as in test_resumable_approvals)."""

from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

import pytest
from anthropic.types import TextBlock, ToolUseBlock

from app.config import get_settings
from app.core import engine as engine_mod
from app.core import llm_router
from app.core.engine import AgentEngine
from app.core.providers.base import LLMResponse, ToolCall
from app.core.run_state import EngineSuspended
from app.tools.base import Tool

pytestmark = pytest.mark.asyncio


class _Slow(Tool):
    """Sleeps *delay* seconds, counting how many of its kind run at once."""
    input_schema = {"type": "object", "properties": {}}
    live = 0
    peak = 0

    def __init__(self, name: str, delay: float, parallel: bool = True) -> None:
        self.name, self.description, self.delay = name, f"{name} tool", delay
        self.parallel_safe = parallel
        self.finished: list[str] = []

    async def _run(self, q: str = "", **_kw):
        _Slow.live += 1
        _Slow.peak = max(_Slow.peak, _Slow.live)
        try:
            await asyncio.sleep(self.delay)
        finally:
            _Slow.live -= 1
        self.finished.append(q)
        return f"{self.name}:{q}"


class _FakeDB:
    async def execute(self, *_a, **_kw):
        return SimpleNamespace(all=lambda: [])


def _turn(*calls: tuple[str, str]) -> LLMResponse:
    return LLMResponse(
        text="", tool_calls=[ToolCall(id=cid, name=name, input={"q": cid}) for cid, name in calls],
        stop_reason="tool_use", input_tokens=100, output_tokens=10,
        raw_response=SimpleNamespace(content=[ToolUseBlock(type="tool_use", id=c, name=n, input={"q": c})
                                              for c, n in calls]),
    )


def _final() -> LLMResponse:
    return LLMResponse(text="done", stop_reason="end_turn", input_tokens=100, output_tokens=5,
                       raw_response=SimpleNamespace(content=[TextBlock(type="text", text="done")]))


@pytest.fixture
def run_with(monkeypatch):
    """run_with(tools, turns, **agent) → (EngineResult, events, seconds)."""
    _Slow.live = _Slow.peak = 0
    monkeypatch.setattr(llm_router, "select_model", lambda *a, **kw: "claude-sonnet-5-5")
    monkeypatch.setattr(llm_router, "get_provider", lambda *a, **kw: "anthropic")

    async def go(tools: list[Tool], turns: list[LLMResponse], *, approval_tools=(), guardrails=None,
                 allow_suspend=False):
        script = list(turns)

        async def get_tools(names, scope=None):
            return [t for t in tools if t.name in names]

        async def call(**_kw):
            return script.pop(0)
        monkeypatch.setattr(engine_mod.tool_setup, "get_tools_async", get_tools)
        monkeypatch.setattr(engine_mod.llm_call, "_call_with_streaming", call)
        agent = SimpleNamespace(
            org_id=None, user_id="u", id="a", name="A", tools=[t.name for t in tools], model_preference="auto",
            system_prompt="s", prompt_template_id=None, collaboration_config=None, max_steps=10, max_budget=10.0,
            guardrails=guardrails,
            approval_config={"enabled": True, "tools": list(approval_tools), "timeout_seconds": 600}
            if approval_tools else None,
        )
        run = SimpleNamespace(id="r", user_id="u", task="t", attachments=None, debug_mode=False,
                              root_run_id=None, depth=0)
        events: list[tuple[str, dict]] = []

        async def emit(event, data):
            events.append((event, data))
        t0 = time.perf_counter()
        result = await AgentEngine().run(agent=agent, run=run, user_tier="pro", db=_FakeDB(), emit=emit,
                                         allow_suspend=allow_suspend)
        return result, events, time.perf_counter() - t0
    return go


async def test_calls_of_one_turn_take_as_long_as_the_slowest_not_the_sum(run_with):
    a, b, c = _Slow("web_search", 0.3), _Slow("web_scrape", 0.2), _Slow("pdf_read", 0.1)
    result, events, took = await run_with([a, b, c], [_turn(("c1", "web_search"), ("c2", "web_scrape"),
                                                            ("c3", "pdf_read")), _final()])
    assert took < 0.5 and _Slow.peak == 3  # in turn it would be ≥ 0.6 s
    calls = result.steps[0]["tool_calls"]
    # In the calls' order (c3 finished first), one group, each its own time.
    assert [c["id"] for c in calls] == ["c1", "c2", "c3"]
    assert {c["parallel_group"] for c in calls} == {"1.0"}
    assert [c["result"] for c in calls] == ["web_search:c1", "web_scrape:c2", "pdf_read:c3"]
    assert 250 <= calls[0]["duration_ms"] < 450 and calls[2]["duration_ms"] < 250
    kinds = [e for e, _ in events if e in ("tool_call", "tool_result")]
    assert kinds[:3] == ["tool_call"] * 3 and kinds.count("tool_result") == 3


async def test_no_more_at_once_than_the_limit(run_with, monkeypatch):
    monkeypatch.setattr(get_settings(), "TOOL_CALL_CONCURRENCY", 2)
    tools = [_Slow("web_search", 0.15)]
    turn = _turn(*[(f"c{i}", "web_search") for i in range(5)])
    result, _e, took = await run_with(tools, [turn, _final()])
    assert _Slow.peak == 2 and 0.4 <= took < 0.7  # three rounds of 0.15 s
    assert [c["result"] for c in result.steps[0]["tool_calls"]] == [f"web_search:c{i}" for i in range(5)]


async def test_a_limit_of_one_is_one_at_a_time_as_before(run_with, monkeypatch):
    monkeypatch.setattr(get_settings(), "TOOL_CALL_CONCURRENCY", 1)
    result, _e, took = await run_with([_Slow("web_search", 0.1)], [_turn(("a", "web_search"), ("b", "web_search")), _final()])
    assert _Slow.peak == 1 and took >= 0.2
    assert all("parallel_group" not in c for c in result.steps[0]["tool_calls"])


async def test_a_tool_not_marked_parallel_safe_runs_alone_in_order(run_with):
    send = _Slow("email_send", 0.1, parallel=False)
    search = _Slow("web_search", 0.1)
    result, _e, _t = await run_with([send, search], [
        _turn(("s1", "web_search"), ("e1", "email_send"), ("s2", "web_search"), ("s3", "web_search")), _final()])
    calls = result.steps[0]["tool_calls"]
    assert [c["id"] for c in calls] == ["s1", "e1", "s2", "s3"]
    assert "parallel_group" not in calls[0] and "parallel_group" not in calls[1]  # s1 alone before the barrier
    assert calls[2]["parallel_group"] == calls[3]["parallel_group"] == "1.2"


async def test_a_pause_for_approval_finds_every_call_before_it_done(run_with):
    search, send = _Slow("web_search", 0.05), _Slow("email_send", 0.05)
    with pytest.raises(EngineSuspended) as paused:
        await run_with([search, send], [_turn(("s1", "web_search"), ("s2", "web_search"), ("e1", "email_send"),
                                              ("s3", "web_search")), _final()],
                       approval_tools=("email_send",), allow_suspend=True)
    pending = paused.value.state["pending"]
    assert pending["index"] == 2 and [r["id"] for r in pending["results"]] == ["s1", "s2"]
    assert sorted(search.finished) == ["s1", "s2"] and send.finished == []  # s3 waits for the decision


async def test_tools_guardrails_could_lock_run_in_order(run_with):
    """After an injection is seen, acting tools need a person: in order, s1's
    result could lock s2 — so with locking on they don't run together."""
    search = _Slow("web_search", 0.1)
    result, _e, took = await run_with([search], [_turn(("s1", "web_search"), ("s2", "web_search")), _final()],
                                      guardrails={"injection": {"mode": "warn", "lock_actions": True}})
    assert _Slow.peak == 1 and all("parallel_group" not in c for c in result.steps[0]["tool_calls"])
    # Tools a lock never applies to (reading the knowledge base) still run together.
    kb = _Slow("search_knowledge", 0.1)
    result, _e, _t = await run_with([kb], [_turn(("k1", "search_knowledge"), ("k2", "search_knowledge")), _final()],
                                    guardrails={"injection": {"mode": "warn", "lock_actions": True}})
    assert _Slow.peak == 2
