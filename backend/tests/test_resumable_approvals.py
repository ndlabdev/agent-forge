"""Engine suspend / resume on human approval.

The LLM, tools and DB are faked: a scripted sequence of model responses drives
AgentEngine.run so the tests can assert exactly which tools ran, what the
snapshot holds, and that a resumed run continues where it paused — without
re-running tools or re-calling the model for the paused step.
"""

from __future__ import annotations

import copy
import json
from types import SimpleNamespace

import pytest
from anthropic.types import TextBlock, ThinkingBlock, ToolUseBlock
import anthropic
import httpx2

from app.core import engine as engine_mod
from app.core import llm_router
from app.core.engine import AgentEngine
from app.core.providers.base import LLMResponse, ToolCall
from app.core.run_state import (
    MAX_SNAPSHOT_BYTES,
    SNAPSHOT_VERSION,
    EngineSuspended,
    SnapshotError,
    check_size,
    dump_messages,
    load_messages,
)
from app.models.approval_request import ApprovalStatus
from app.models.run import RunStatus
from app.tools.base import Tool


# ── Fakes ────────────────────────────────────────────────────


class _CountingTool(Tool):
    def __init__(self, name: str) -> None:
        self.name = name
        self.description = f"{name} tool"
        self.input_schema = {"type": "object", "properties": {}}
        self.calls: list[dict] = []

    async def _run(self, **kwargs):
        self.calls.append(kwargs)
        return f"{self.name}-result"


class _FakeDB:
    async def execute(self, *_a, **_kw):
        return SimpleNamespace(all=lambda: [])


def _tool_use(*calls: tuple[str, str], tokens: int = 100) -> LLMResponse:
    blocks = [ToolUseBlock(type="tool_use", id=cid, name=name, input={"q": cid}) for cid, name in calls]
    return LLMResponse(
        text="",
        tool_calls=[ToolCall(id=cid, name=name, input={"q": cid}) for cid, name in calls],
        stop_reason="tool_use",
        input_tokens=tokens,
        output_tokens=10,
        raw_response=SimpleNamespace(content=blocks),
    )


def _final(text: str, tokens: int = 200) -> LLMResponse:
    return LLMResponse(
        text=text, stop_reason="end_turn", input_tokens=tokens, output_tokens=5,
        raw_response=SimpleNamespace(content=[TextBlock(type="text", text=text)]),
    )


@pytest.fixture
def harness(monkeypatch):
    """Scripted engine: returns (tools, script, sent) — `script` is the list of
    responses the fake model returns in order; `sent` records the messages
    passed on each model call."""
    tools = {"safe": _CountingTool("safe"), "danger": _CountingTool("danger")}
    script: list[LLMResponse] = []
    sent: list[list[dict]] = []

    async def fake_get_tools(names, user_id=None):
        return [tools[n] for n in names if n in tools]

    async def fake_call(**kwargs):
        sent.append(copy.deepcopy(kwargs["messages"]))
        return script.pop(0)

    monkeypatch.setattr(engine_mod, "get_tools_async", fake_get_tools)
    monkeypatch.setattr(engine_mod, "_call_with_streaming", fake_call)
    monkeypatch.setattr(llm_router, "select_model", lambda *a, **kw: "claude-sonnet-5-5")
    monkeypatch.setattr(llm_router, "get_provider", lambda *a, **kw: "anthropic")
    return tools, script, sent


def _agent(approval_tools=("danger",), timeout=7200):
    return SimpleNamespace(org_id=None, user_id="user-1", 
        id="agent-1", name="Agent", tools=["safe", "danger"], model_preference="auto",
        system_prompt="You are helpful.", prompt_template_id=None,
        collaboration_config=None, max_steps=10, max_budget=10.0,
        approval_config={"enabled": True, "tools": list(approval_tools), "timeout_seconds": timeout},
    )


def _run():
    return SimpleNamespace(
        id="run-1", user_id="user-1", task="do it", attachments=None,
        debug_mode=False, root_run_id=None, depth=0,
    )


async def _start(agent, run, **kw):
    return await AgentEngine().run(
        agent=agent, run=run, user_tier="pro", db=_FakeDB(), allow_suspend=True, **kw,
    )


def _roundtrip(state: dict) -> dict:
    """What the worker does: store in JSONB, read back."""
    check_size(state)
    return json.loads(json.dumps(state))


# ── Suspend ──────────────────────────────────────────────────


@pytest.mark.asyncio
class TestSuspend:
    async def test_pauses_before_approval_tool_after_running_earlier_calls(self, harness):
        tools, script, _ = harness
        script.append(_tool_use(("c1", "safe"), ("c2", "danger")))

        with pytest.raises(EngineSuspended) as ei:
            await _start(_agent(), _run())

        assert len(tools["safe"].calls) == 1
        assert tools["danger"].calls == []
        approval = ei.value.approval
        assert approval["tool_name"] == "danger" and approval["step"] == 1
        assert approval["timeout_seconds"] == 7200
        state = ei.value.state
        assert state["v"] == SNAPSHOT_VERSION
        pending = state["pending"]
        assert pending["index"] == 1 and pending["approval_id"] == approval["id"]
        assert [r["id"] for r in pending["results"]] == ["c1"]
        assert state["steps"] == []  # the paused step isn't complete yet
        assert state["tool_names"] == ["safe", "danger"]
        _roundtrip(state)

    async def test_without_allow_suspend_waits_inline(self, harness):
        tools, script, _ = harness
        script.extend([_tool_use(("c1", "danger")), _final("ok")])
        waited = []

        async def fake_wait(**kw):
            waited.append(kw)
            return ApprovalStatus.APPROVED

        result = await _InlineWaitEngine(fake_wait).run(
            agent=_agent(), run=_run(), user_tier="pro", db=_FakeDB(), allow_suspend=False,
        )
        assert result.result == "ok"
        assert len(waited) == 1 and len(tools["danger"].calls) == 1

    async def test_snapshot_failure_falls_back_to_inline_wait(self, harness, monkeypatch):
        tools, script, _ = harness
        script.extend([_tool_use(("c1", "danger")), _final("ok")])

        def boom(_state):
            raise SnapshotError("too big")

        monkeypatch.setattr(engine_mod, "check_size", boom)
        waited = []

        async def fake_wait(**kw):
            waited.append(kw)
            return ApprovalStatus.APPROVED

        result = await _InlineWaitEngine(fake_wait).run(
            agent=_agent(timeout=86400), run=_run(), user_tier="pro", db=_FakeDB(), allow_suspend=True,
        )
        assert result.result == "ok" and len(tools["danger"].calls) == 1
        # Inline waits are capped at the pre-existing 1h ceiling.
        assert waited[0]["timeout"] == engine_mod.MAX_INLINE_APPROVAL_WAIT_SECONDS


class _InlineWaitEngine(AgentEngine):
    """AgentEngine whose inline approval wait (bound inside run()) is replaced
    by *fake_wait* — the real one needs Postgres + Redis."""

    def __init__(self, fake_wait) -> None:
        object.__setattr__(self, "_fake_wait", fake_wait)

    def __setattr__(self, name, value):
        if name == "_wait_for_approval":
            value = self._fake_wait
        super().__setattr__(name, value)


# ── Resume ───────────────────────────────────────────────────


async def _pause(harness, *responses):
    tools, script, sent = harness
    script.extend(responses)
    with pytest.raises(EngineSuspended) as ei:
        await _start(_agent(), _run())
    return _roundtrip(ei.value.state)


@pytest.mark.asyncio
class TestResume:
    async def test_approved_runs_tool_once_and_continues(self, harness):
        tools, script, sent = harness
        state = await _pause(harness, _tool_use(("c1", "safe"), ("c2", "danger"), tokens=100))
        calls_before_resume = len(sent)

        script.append(_final("all done", tokens=300))
        result = await _start(_agent(), _run(), resume_state=state, approval_decision=ApprovalStatus.APPROVED)

        assert result.result == "all done"
        assert len(tools["safe"].calls) == 1  # not re-run on resume
        assert len(tools["danger"].calls) == 1
        assert len(sent) == calls_before_resume + 1  # paused step not re-asked
        # Totals accumulate across the pause: 110 (step 1) + 305 (step 2).
        assert result.total_tokens == 415
        assert [s["step"] for s in result.steps] == [1, 2]
        assert [t["name"] for t in result.steps[0]["tool_calls"]] == ["safe", "danger"]

        # The model saw: task, assistant tool_use turn, both results in order.
        msgs = sent[-1]
        assert msgs[0] == {"role": "user", "content": "do it"}
        assert msgs[1]["role"] == "assistant"
        assert [b["id"] for b in msgs[1]["content"]] == ["c1", "c2"]
        results = msgs[2]["content"]
        assert [(r["tool_use_id"], r["content"], r["is_error"]) for r in results] == [
            ("c1", "safe-result", False), ("c2", "danger-result", False),
        ]

    async def test_rejected_skips_tool(self, harness):
        tools, script, sent = harness
        state = await _pause(harness, _tool_use(("c1", "danger")))
        script.append(_final("ok"))
        await _start(_agent(), _run(), resume_state=state, approval_decision=ApprovalStatus.REJECTED)
        assert tools["danger"].calls == []
        r = sent[-1][2]["content"][0]
        assert r["is_error"] is True and "rejected" in r["content"]

    async def test_expired_skips_tool_with_expiry_message(self, harness):
        tools, script, sent = harness
        state = await _pause(harness, _tool_use(("c1", "danger")))
        script.append(_final("ok"))
        await _start(_agent(), _run(), resume_state=state, approval_decision=ApprovalStatus.EXPIRED)
        assert tools["danger"].calls == []
        assert "expired" in sent[-1][2]["content"][0]["content"]

    async def test_second_approval_pauses_again_with_progress_kept(self, harness):
        tools, script, _ = harness
        state = await _pause(harness, _tool_use(("c1", "danger")))
        script.append(_tool_use(("c2", "danger")))
        with pytest.raises(EngineSuspended) as ei:
            await _start(_agent(), _run(), resume_state=state, approval_decision=ApprovalStatus.APPROVED)
        state2 = _roundtrip(ei.value.state)
        assert len(tools["danger"].calls) == 1
        assert [s["step"] for s in state2["steps"]] == [1]
        assert state2["pending"]["step_num"] == 2
        assert state2["tool_call_count"] == 2

    async def test_resume_requires_a_decision(self, harness):
        state = await _pause(harness, _tool_use(("c1", "danger")))
        with pytest.raises(RuntimeError, match="no decision"):
            await _start(_agent(), _run(), resume_state=state, approval_decision=None)

    async def test_resume_rejects_unknown_snapshot_version(self, harness):
        state = await _pause(harness, _tool_use(("c1", "danger")))
        state["v"] = 999
        with pytest.raises(RuntimeError, match="snapshot version"):
            await _start(_agent(), _run(), resume_state=state, approval_decision=ApprovalStatus.APPROVED)

    async def test_frozen_system_prompt_and_tools_survive_agent_edits(self, harness, monkeypatch):
        tools, script, _ = harness
        state = await _pause(harness, _tool_use(("c1", "danger")))
        edited = _agent()
        edited.system_prompt = "EDITED"
        edited.tools = ["safe"]  # user removed 'danger' while the run was paused
        captured = {}

        async def capture(**kwargs):
            captured.update(kwargs)
            return _final("ok")

        monkeypatch.setattr(engine_mod, "_call_with_streaming", capture)
        await _start(edited, _run(), resume_state=state, approval_decision=ApprovalStatus.APPROVED)
        # The prompt frozen at the pause (with that day's date line), not the edit.
        assert captured["system_prompt"].startswith("You are helpful.\n\nToday's date: ")
        assert "EDITED" not in captured["system_prompt"]
        assert [t.name for t in captured["tools"]] == ["safe", "danger"]
        assert len(tools["danger"].calls) == 1


# ── Snapshot fidelity ────────────────────────────────────────


class TestSnapshotFidelity:
    def test_anthropic_blocks_replay_byte_identical_to_sdk_wire_format(self):
        blocks = [
            ThinkingBlock(type="thinking", thinking="", signature="sig-abc"),
            TextBlock(type="text", text="checking"),
            ToolUseBlock(type="tool_use", id="t1", name="danger", input={"q": 1}),
        ]
        messages = [
            {"role": "user", "content": "task"},
            {"role": "assistant", "content": blocks},
        ]
        restored = load_messages(json.loads(json.dumps(dump_messages(messages))))
        # Compare the actual HTTP request bodies the SDK sends (public API +
        # mock transport), so the test doesn't depend on SDK internals.
        assert _wire_messages(restored) == _wire_messages(messages)

    def test_gemini_parts_keep_thought_signature(self):
        from google.genai import types
        part = types.Part(
            function_call=types.FunctionCall(name="calc", args={"x": 1}),
            thought_signature=b"\x00\xffsig",
        )
        restored = load_messages(json.loads(json.dumps(dump_messages(
            [{"role": "model", "parts": [part]}]
        ))))
        assert restored[0]["parts"][0] == part

    def test_unserializable_and_oversized_and_nul_rejected(self):
        with pytest.raises(SnapshotError):
            dump_messages([{"role": "user", "content": [object()]}])
        with pytest.raises(SnapshotError):
            check_size({"x": "a" * (MAX_SNAPSHOT_BYTES + 1)})
        with pytest.raises(SnapshotError):
            check_size({"x": "bad\x00byte"})


def _wire_messages(messages: list[dict]) -> list:
    """The `messages` JSON the Anthropic SDK actually puts on the wire."""
    sent: list[dict] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return httpx2.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": "m",
            "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn",
            "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
        })

    client = anthropic.Anthropic(
        api_key="test", http_client=httpx2.Client(transport=httpx2.MockTransport(handler)),
    )
    client.messages.create(model="m", max_tokens=1, messages=messages)
    return sent[0]["messages"]


class TestRunStatusGroups:
    def test_waiting_is_active_but_not_in_progress_or_terminal(self):
        assert RunStatus.WAITING_APPROVAL in RunStatus.ACTIVE
        assert RunStatus.WAITING_APPROVAL not in RunStatus.IN_PROGRESS
        assert RunStatus.WAITING_APPROVAL not in RunStatus.TERMINAL
        assert RunStatus.IN_PROGRESS < RunStatus.ACTIVE
        # A run that waits for a person holds no worker: the plan's limit of concurrent runs doesn't count it.
        assert RunStatus.WAITING_APPROVAL not in RunStatus.COUNTED
        assert len(RunStatus.WAITING_APPROVAL) <= 20  # runs.status is String(20)
