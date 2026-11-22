"""What the engine keeps of a run's tool calls: the full result in debug mode,
and the evidence an artifact tool checks its numbers against — read when the
tool runs, so it holds the task and the results of the calls before it.

The model, tools and DB are faked: a scripted sequence of responses drives
AgentEngine.run.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from anthropic.types import TextBlock, ToolUseBlock

from app.core import engine as engine_mod
from app.core import llm_router
from app.core.engine import AgentEngine
from app.core.providers.base import LLMResponse, ToolCall
from app.tools.base import Tool


class _Lookup(Tool):
    name = "lookup"
    description = "lookup tool"
    input_schema = {"type": "object", "properties": {}}

    async def _run(self, **kwargs):
        return "revenue was 4,210 in March"


class _Artifact(Tool):
    """Stands in for create_artifact: records the evidence it would check against."""
    name = "create_artifact"
    description = "artifact tool"
    input_schema = {"type": "object", "properties": {}}

    def __init__(self) -> None:
        self.seen: list = []

    def set_artifact_context(self, *, agent_id, evidence, source_ids) -> None:
        self._evidence = evidence

    async def _run(self, **kwargs):
        self.seen.append(self._evidence())
        return "shown"


class _FakeDB:
    async def execute(self, *_a, **_kw):
        return SimpleNamespace(all=lambda: [])


def _tool_use(cid: str, name: str) -> LLMResponse:
    return LLMResponse(
        text="", tool_calls=[ToolCall(id=cid, name=name, input={})], stop_reason="tool_use",
        input_tokens=100, output_tokens=10,
        raw_response=SimpleNamespace(content=[ToolUseBlock(type="tool_use", id=cid, name=name, input={})]),
    )


def _final(text: str) -> LLMResponse:
    return LLMResponse(
        text=text, stop_reason="end_turn", input_tokens=100, output_tokens=5,
        raw_response=SimpleNamespace(content=[TextBlock(type="text", text=text)]),
    )


@pytest.fixture
def engine_with(monkeypatch):
    def setup(tools: list[Tool], script: list[LLMResponse]):
        async def get_tools(names, scope=None):
            return [t for t in tools if t.name in names]

        async def call(**_kw):
            return script.pop(0)

        monkeypatch.setattr(engine_mod.tool_setup, "get_tools_async", get_tools)
        monkeypatch.setattr(engine_mod.llm_call, "_call_with_streaming", call)
        monkeypatch.setattr(llm_router, "select_model", lambda *a, **kw: "claude-sonnet-5-5")
        monkeypatch.setattr(llm_router, "get_provider", lambda *a, **kw: "anthropic")
        agent = SimpleNamespace(
            org_id=None, user_id="user-1", id="agent-1", name="Agent", tools=[t.name for t in tools],
            model_preference="auto", system_prompt="You are helpful.", prompt_template_id=None,
            collaboration_config=None, approval_config=None, max_steps=10, max_budget=10.0,
        )
        return agent
    return setup


def _run(debug: bool = False):
    return SimpleNamespace(
        id="run-1", user_id="user-1", task="How did March go?", attachments=None,
        debug_mode=debug, root_run_id=None, depth=0,
    )


@pytest.mark.asyncio
async def test_debug_mode_keeps_the_full_tool_result(engine_with):
    for debug in (True, False):
        agent = engine_with([_Lookup()], [_tool_use("c1", "lookup"), _final("done")])
        result = await AgentEngine().run(agent=agent, run=_run(debug), user_tier="pro", db=_FakeDB())
        call = result.steps[0]["tool_calls"][0]
        assert call["result"] == "revenue was 4,210 in March"
        assert call.get("full_result") == ("revenue was 4,210 in March" if debug else None)


@pytest.mark.asyncio
async def test_artifact_evidence_holds_the_task_and_earlier_tool_results(engine_with):
    artifact = _Artifact()
    agent = engine_with(
        [_Lookup(), artifact],
        [_tool_use("c1", "lookup"), _tool_use("c2", "create_artifact"), _final("done")],
    )
    await AgentEngine().run(agent=agent, run=_run(), user_tier="pro", db=_FakeDB())
    assert len(artifact.seen) == 1
    texts, calls = artifact.seen[0]
    assert any("How did March go?" in t for t in texts)  # what the user wrote
    assert "revenue was 4,210 in March" in json.dumps(calls)  # the lookup that ran before it
