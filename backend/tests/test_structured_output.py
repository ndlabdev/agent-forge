"""Structured output: schema checks, provider forms, validation and the
engine's check → repair → fail loop (model faked, as in test_resumable_approvals)."""

from __future__ import annotations

import copy
import json
from types import SimpleNamespace

import pytest
from anthropic.types import TextBlock
from pydantic import ValidationError

from app.core import engine as engine_mod
from app.core import llm_router, structured
from app.core.engine import AgentEngine
from app.core.providers.base import LLMResponse
from app.schemas.agent import AgentUpdate

SCHEMA = {
    "type": "object",
    "properties": {
        "sentiment": {"type": "string", "enum": ["positive", "neutral", "negative"]},
        "score": {"type": "number", "minimum": 0, "maximum": 1},
        "tags": {"type": "array", "items": {"type": "string"}, "maxItems": 3},
        "contact": {"type": "object", "properties": {"email": {"type": "string", "format": "email"}}},
    },
    "required": ["sentiment", "score"],
}


# ── Schema checks (what the API accepts) ─────────────────────


class TestCheckSchema:
    def test_accepts_supported_subset(self):
        assert structured.check_schema(SCHEMA) is SCHEMA

    @pytest.mark.parametrize("schema, needle", [
        ({"type": "array", "items": {"type": "string"}}, "top level"),
        ({"type": "object", "properties": {"a": {"$ref": "#/$defs/x"}}}, "$ref"),
        ({"type": "object", "$defs": {}}, "$defs"),
        ({"type": "object", "properties": {"a": {"type": "string", "pattern": "(a+)+$"}}}, "pattern"),
        ({"type": "object", "patternProperties": {".*": {"type": "string"}}}, "patternProperties"),
        ({"type": "object", "properties": {"a": {"type": "strng"}}}, "unknown type"),
        ({"type": "object", "properties": {"a": {}}}, "needs a 'type'"),
        ({"type": "object", "properties": {"a": {"type": "array"}}}, "needs 'items'"),
        ({"type": "object", "required": ["missing"], "properties": {}}, "isn't in properties"),
        ({"type": "object", "additionalProperties": True}, "only false"),
        ({"type": "object", "properties": {"a": {"type": "string", "format": "phone"}}}, "format"),
        ({"type": "object", "if": {}}, "isn't supported"),
        ({"type": "object", "properties": {"a": {"type": "string", "enum": []}}}, "enum"),
        ({"type": "object", "properties": {"a": {"type": "integer", "minimum": "1"}}}, "must be a number"),
    ])
    def test_refuses(self, schema, needle):
        with pytest.raises(structured.SchemaError, match=None) as exc:
            structured.check_schema(schema)
        assert needle in str(exc.value)

    def test_depth_nodes_and_size_limits(self):
        deep: dict = {"type": "string"}
        for _ in range(7):
            deep = {"type": "object", "properties": {"x": deep}}
        with pytest.raises(structured.SchemaError, match="nested too deeply"):
            structured.check_schema(deep)
        wide = {"type": "object", "properties": {f"f{i}": {"type": "string"} for i in range(250)}}
        with pytest.raises(structured.SchemaError, match="too many fields"):
            structured.check_schema(wide)
        big = {"type": "object", "description": "x" * 999,
               "properties": {f"f{i}": {"type": "string", "description": "y" * 900} for i in range(40)}}
        with pytest.raises(structured.SchemaError, match="too large"):
            structured.check_schema(big)

    def test_api_validation_and_clear(self):
        with pytest.raises(ValidationError):
            AgentUpdate(output_schema={"type": "object", "properties": {"a": {"$ref": "x"}}})
        assert AgentUpdate(output_schema=None).model_dump(exclude_unset=True) == {"output_schema": None}


# ── Provider forms ───────────────────────────────────────────


class TestNativeForms:
    def test_anthropic_closes_objects_and_drops_local_constraints(self):
        s = structured.for_anthropic(SCHEMA)
        assert s["additionalProperties"] is False
        assert s["properties"]["contact"]["additionalProperties"] is False
        assert "minimum" not in s["properties"]["score"] and "maxItems" not in s["properties"]["tags"]
        assert "minimum" in SCHEMA["properties"]["score"]  # original untouched

    def test_openai_strict_makes_optionals_nullable(self):
        s, strict = structured.for_openai(SCHEMA)
        assert strict
        assert set(s["required"]) == {"sentiment", "score", "tags", "contact"}
        assert s["properties"]["tags"]["type"] == ["array", "null"]
        assert s["properties"]["sentiment"]["type"] == "string"  # required stays non-null
        assert s["properties"]["contact"]["required"] == ["email"]

    def test_strip_optional_nulls_restores_owner_shape(self):
        value = {"sentiment": "neutral", "score": 0.5, "tags": None, "contact": {"email": None}}
        assert structured.strip_optional_nulls(value, SCHEMA) == {"sentiment": "neutral", "score": 0.5, "contact": {}}

    def test_native_ok_rules(self):
        assert not structured.native_ok("anthropic", "claude-sonnet-5-5", has_tools=True, has_kb=True)
        assert structured.native_ok("anthropic", "claude-sonnet-5-5", has_tools=True, has_kb=False)
        assert not structured.native_ok("google", "gemini-2.5-flash", has_tools=True, has_kb=False)
        assert structured.native_ok("google", "gemini-2.5-flash", has_tools=False, has_kb=False)
        assert structured.native_ok("google", "gemini-3.5-flash-lite", has_tools=True, has_kb=False)


# ── Parsing & validation ─────────────────────────────────────


class TestValidate:
    @pytest.mark.parametrize("text", [
        '{"a": 1}', '```json\n{"a": 1}\n```', 'Here you go:\n{"a": 1}\nDone.', '  ```\n{"a": 1}```',
    ])
    def test_parse_tolerates_fences_and_wrapping(self, text):
        assert structured.parse(text) == {"a": 1}

    def test_parse_rejects_non_json(self):
        with pytest.raises(ValueError):
            structured.parse("positive")

    def test_valid(self):
        assert structured.validate({"sentiment": "positive", "score": 0.9, "tags": ["a"]}, SCHEMA) == []

    def test_errors_name_paths_not_values(self):
        errors = structured.validate(
            {"sentiment": "angry", "score": 7, "tags": ["a", "b", "c", "d"], "contact": {"email": "secret-value"}},
            SCHEMA,
        )
        assert any(e.startswith("$.sentiment: must be one of") for e in errors)
        assert "$.score: more than the maximum 1" in errors
        assert "$.tags: more than 3 items" in errors
        assert "$.contact.email: not a valid email" in errors
        assert not any("secret-value" in e or "angry" in e for e in errors)

    def test_missing_type_and_extra(self):
        closed = {**SCHEMA, "additionalProperties": False}
        errors = structured.validate({"score": "high", "extra": 1}, closed)
        assert "$.sentiment: required field is missing" in errors
        assert "$.score: expected number, got text" in errors
        assert "$: unexpected field 'extra'" in errors

    def test_booleans_are_not_numbers_and_integers(self):
        s = {"type": "object", "properties": {"n": {"type": "integer"}}}
        assert structured.validate({"n": True}, s)
        assert structured.validate({"n": 3.0}, s) == []
        assert structured.validate({"n": 3.5}, s)

    def test_error_count_is_bounded(self):
        s = {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "integer"}}}}
        assert len(structured.validate({"items": ["x"] * 100}, s)) == structured.MAX_ERRORS

    def test_formats_and_anyof(self):
        s = {"type": "object", "properties": {
            "d": {"type": "string", "format": "date"}, "t": {"type": "string", "format": "date-time"},
            "u": {"type": "string", "format": "uuid"}, "w": {"type": "string", "format": "uri"},
            "v": {"anyOf": [{"type": "string"}, {"type": "integer"}]},
        }}
        ok = {"d": "2026-10-06", "t": "2026-10-06T10:00:00Z", "u": "6ac0dfc0-0000-4000-8000-000000000000",
              "w": "https://example.com", "v": 3}
        assert structured.validate(ok, s) == []
        bad = {"d": "06/10/2026", "t": "2026-10-06", "u": "nope", "w": "not a uri", "v": [1]}
        assert len(structured.validate(bad, s)) == 5


# ── Engine loop ──────────────────────────────────────────────


class _FakeDB:
    async def execute(self, *_a, **_kw):
        return SimpleNamespace(all=lambda: [])


def _final(text: str, stop: str = "end_turn") -> LLMResponse:
    return LLMResponse(text=text, stop_reason=stop, input_tokens=100, output_tokens=5,
                       raw_response=SimpleNamespace(content=[TextBlock(type="text", text=text)]))


@pytest.fixture
def harness(monkeypatch):
    script: list[LLMResponse] = []
    calls: list[dict] = []

    async def fake_get_tools(names, user_id=None):
        return []

    async def fake_call(**kwargs):
        calls.append(copy.deepcopy({k: kwargs[k] for k in ("system_prompt", "messages", "output_schema")}))
        return script.pop(0)

    async def nothing(*_a, **_kw):
        return []

    monkeypatch.setattr(engine_mod, "get_tools_async", fake_get_tools)
    monkeypatch.setattr(engine_mod, "_call_with_streaming", fake_call)
    monkeypatch.setattr(engine_mod.memory, "recall", nothing)
    monkeypatch.setattr(llm_router, "select_model", lambda *a, **kw: "claude-sonnet-5-5")
    monkeypatch.setattr(llm_router, "get_provider", lambda *a, **kw: "anthropic")
    return script, calls


def _agent(schema=SCHEMA):
    return SimpleNamespace(
        id="agent-1", name="Agent", tools=[], model_preference="auto", system_prompt="Classify reviews.",
        prompt_template_id=None, collaboration_config=None, max_steps=10, max_budget=10.0,
        approval_config=None, output_schema=schema, guardrails=None,
    )


def _run():
    return SimpleNamespace(id="run-1", user_id="user-1", task="Great product!", attachments=None,
                           debug_mode=False, root_run_id=None, depth=0)


async def _go(agent):
    return await AgentEngine().run(agent=agent, run=_run(), user_tier="pro", db=_FakeDB())


@pytest.mark.asyncio
class TestEngine:
    async def test_valid_answer_is_parsed_and_native_schema_sent(self, harness):
        script, calls = harness
        script.append(_final('```json\n{"sentiment": "positive", "score": 0.9}\n```'))
        result = await _go(_agent())
        assert result.output == {"sentiment": "positive", "score": 0.9}
        assert json.loads(result.result) == result.output
        assert "## Output format" in calls[0]["system_prompt"]
        assert calls[0]["output_schema"]["anthropic"]["additionalProperties"] is False
        assert result.steps[-1]["output_check"] == {"valid": True, "errors": []}

    async def test_invalid_answer_is_repaired(self, harness):
        script, calls = harness
        script += [_final('{"sentiment": "great"}'), _final('{"sentiment": "positive", "score": 1}')]
        result = await _go(_agent())
        assert result.output == {"sentiment": "positive", "score": 1}
        repair = calls[1]["messages"][-1]["content"]
        assert "didn't match the required output schema" in repair
        assert "$.score: required field is missing" in repair
        assert len(result.steps) == 2 and result.steps[0]["output_check"]["valid"] is False

    async def test_fails_after_two_repairs(self, harness):
        script, _ = harness
        script += [_final("not json")] * 3
        with pytest.raises(RuntimeError, match="Answer didn't match the output schema") as exc:
            await _go(_agent())
        assert len(exc.value.steps) == 3  # kept for the run page

    async def test_cut_off_answer_asks_for_shorter(self, harness):
        script, calls = harness
        script += [_final('{"sentiment": "pos', stop="max_tokens"), _final('{"sentiment": "neutral", "score": 0}')]
        result = await _go(_agent())
        assert result.output["sentiment"] == "neutral"
        assert "cut off" in calls[1]["messages"][-1]["content"]

    async def test_no_schema_keeps_plain_text(self, harness):
        script, calls = harness
        script.append(_final("Just text"))
        result = await _go(_agent(schema=None))
        assert result.output is None and result.result == "Just text"
        assert calls[0]["output_schema"] is None and "## Output format" not in calls[0]["system_prompt"]

    async def test_stored_invalid_schema_fails_cleanly(self, harness):
        bad = {"type": "object", "properties": {"a": {"$ref": "http://169.254.169.254/"}}}
        with pytest.raises(RuntimeError, match="Invalid output schema"):
            await _go(_agent(schema=bad))
