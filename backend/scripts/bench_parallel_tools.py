"""Before/after for parallel tool calls: replays recorded runs through the real
engine, one tool at a time (TOOL_CALL_CONCURRENCY=1, as before) and then in
parallel, and compares wall-clock time.

Input: a JSON list of runs as exported from `runs.steps` — per step the model
call's latency_ms and each tool call's name and duration_ms (no content). Each
step becomes one scripted model turn that waits its recorded latency; each
tool waits its recorded duration and is parallel_safe exactly as the real tool
of that name (MCP and unknown tools: not). Times are scaled (--scale) so the
replay is quick; percentages don't depend on it.

    python scripts/bench_parallel_tools.py runs.json [--scale 0.1] [--concurrency 4]

Deep Research runs are left out: their read_page / web_search steps come from
the research pipeline, not the engine's tool loop.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
logging.disable(logging.CRITICAL)

from app.config import get_settings  # noqa: E402
from app.core import engine as engine_mod, llm_router  # noqa: E402
from app.core.engine import AgentEngine  # noqa: E402
from app.core.providers.base import LLMResponse, ToolCall  # noqa: E402
from app.tools.base import Tool  # noqa: E402
from app.tools.registry import get_tool  # noqa: E402


def parallel_safe(name: str) -> bool:
    tool = get_tool(name)
    return bool(tool is not None and getattr(tool, "parallel_safe", False))


class Replayed(Tool):
    input_schema = {"type": "object", "properties": {}}

    def __init__(self, name: str, scale: float) -> None:
        self.name, self.description, self.scale = name, name, scale
        self.parallel_safe = parallel_safe(name)

    async def _run(self, ms: int = 0, **_kw):
        await asyncio.sleep(ms / 1000 * self.scale)
        return "ok"


async def replay(run: dict, concurrency: int, scale: float) -> float:
    names = sorted({c["name"] for s in run["steps"] for c in s["calls"]})
    tools = [Replayed(n, scale) for n in names]
    steps = run["steps"]
    turns = []
    for i, s in enumerate(steps):
        calls = [ToolCall(id=f"c{i}_{j}", name=c["name"], input={"ms": c["ms"]}) for j, c in enumerate(s["calls"])]
        turns.append((s["latency_ms"], LLMResponse(
            text="" if calls else "done", tool_calls=calls, stop_reason="tool_use" if calls else "end_turn",
            input_tokens=1, output_tokens=1, raw_response=SimpleNamespace(content=[]))))
    if turns and turns[-1][1].stop_reason == "tool_use":
        turns.append((0, LLMResponse(text="done", stop_reason="end_turn", input_tokens=1, output_tokens=1,
                                     raw_response=SimpleNamespace(content=[]))))

    async def call(**_kw):
        latency, response = turns.pop(0)
        await asyncio.sleep(latency / 1000 * scale)
        return response

    async def get_tools(_names, scope=None):
        return tools

    class Adapter:
        def format_assistant_message(self, r):
            return {"role": "assistant", "content": ""}

        def format_tool_results(self, results):
            return [{"role": "user", "content": ""}]

    agent = SimpleNamespace(org_id=None, user_id="u", id="a", name="A", tools=names, model_preference="auto",
                            system_prompt="s", prompt_template_id=None, collaboration_config=None,
                            max_steps=50, max_budget=1e9, guardrails=None, approval_config=None)
    bench_run = SimpleNamespace(id="r", user_id="u", task="t", attachments=None, debug_mode=False,
                                root_run_id=None, depth=0)

    class DB:
        async def execute(self, *_a, **_kw):
            return SimpleNamespace(all=lambda: [])

    settings = get_settings()
    with mock.patch.object(engine_mod.tool_setup, "get_tools_async", get_tools), \
            mock.patch.object(engine_mod.llm_call, "_call_with_streaming", call), \
            mock.patch.object(llm_router, "select_model", lambda *a, **k: "claude-sonnet-5-5"), \
            mock.patch.object(llm_router, "get_provider", lambda *a, **k: "anthropic"), \
            mock.patch.object(engine_mod.core, "get_adapter", lambda _p: Adapter()), \
            mock.patch.object(engine_mod.core, "MAX_STEPS", 50), \
            mock.patch.object(engine_mod.loop, "MAX_TOOL_CALLS", 10_000), \
            mock.patch.object(settings, "TOOL_CALL_CONCURRENCY", concurrency):
        t0 = time.perf_counter()
        await AgentEngine().run(agent=agent, run=bench_run, user_tier="pro", db=DB())
        return time.perf_counter() - t0


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs")
    ap.add_argument("--scale", type=float, default=0.1)
    ap.add_argument("--concurrency", type=int, default=4)
    args = ap.parse_args()
    runs = [r for r in json.loads(Path(args.runs).read_text())
            if not any(c["name"] == "read_page" for s in r["steps"] for c in s["calls"])]
    print(f"{len(runs)} runs with a step that calls several tools (Deep Research left out)\n")
    print(f"{'run':<10}{'steps':>6}{'calls':>6}{'one at a time':>15}{'parallel':>10}{'saved':>8}")
    total_before = total_after = 0.0
    for r in runs:
        before = await replay(r, 1, args.scale) / args.scale
        after = await replay(r, args.concurrency, args.scale) / args.scale
        total_before += before
        total_after += after
        n_calls = sum(len(s["calls"]) for s in r["steps"])
        print(f"{r['run']:<10}{len(r['steps']):>6}{n_calls:>6}{before:>14.1f}s{after:>9.1f}s{(1 - after / before):>8.0%}")
    print(f"\nall {len(runs)} runs: {total_before:.1f}s → {total_after:.1f}s "
          f"({1 - total_after / total_before:.0%} less wall-clock, concurrency {args.concurrency})")


if __name__ == "__main__":
    asyncio.run(main())
