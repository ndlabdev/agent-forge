"""Unit tests for prompt caching: provider usage parsing, Anthropic cache
breakpoints, cache-aware cost estimation, past-context placement and
cache-stable chat history truncation. Pure logic — provider SDK clients are
replaced with fakes, no network or DB.
"""

from __future__ import annotations

import copy
from types import SimpleNamespace

import pytest

from app.core import engine, llm_router
from app.core.engine import truncate_chat_history
from app.core.engine.context import (
    _CHAT_COMPRESS_CHUNK,
    _CHAT_RECENT_TURNS_FULL,
    _PAST_CONTEXT_POLICY,
    _prepend_past_context,
)
from app.core.llm_router import _ModelInfo, estimate_cost
from app.core.providers import anthropic_adapter, google_adapter, openai_adapter
from app.core.providers.anthropic_adapter import (
    AnthropicAdapter,
    _messages_with_cache,
    _system_with_cache,
    _usage_tokens,
)
from app.core.providers.base import LLMResponse
from app.core.providers.openai_adapter import _cached_prompt_tokens
from app.tools.base import Tool


class _DummyTool(Tool):
    def __init__(self, name: str) -> None:
        self.name = name
        self.description = f"{name} tool"
        self.input_schema = {"type": "object", "properties": {}}

    async def _run(self, **kwargs):
        return "ok"


def _count_cache_controls(obj) -> int:
    """Count cache_control markers anywhere in a nested request payload."""
    if isinstance(obj, dict):
        return int("cache_control" in obj) + sum(_count_cache_controls(v) for v in obj.values())
    if isinstance(obj, list):
        return sum(_count_cache_controls(v) for v in obj)
    return 0


# ── Anthropic: breakpoints ───────────────────────────────────


class TestSystemWithCache:
    def test_non_empty_becomes_cached_block(self):
        out = _system_with_cache("be helpful")
        assert out == [{"type": "text", "text": "be helpful", "cache_control": {"type": "ephemeral"}}]

    def test_empty_left_untouched(self):
        # Empty text blocks are rejected by the API.
        assert _system_with_cache("") == ""


class TestMessagesWithCache:
    def test_string_content_converted_to_marked_block(self):
        msgs = [{"role": "user", "content": "hello"}]
        out = _messages_with_cache(msgs)
        assert out[-1]["content"] == [
            {"type": "text", "text": "hello", "cache_control": {"type": "ephemeral"}}
        ]

    def test_list_content_marks_only_last_block(self):
        msgs = [{"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "a", "content": "1"},
            {"type": "tool_result", "tool_use_id": "b", "content": "2"},
        ]}]
        out = _messages_with_cache(msgs)
        blocks = out[-1]["content"]
        assert "cache_control" not in blocks[0]
        assert blocks[1]["cache_control"] == {"type": "ephemeral"}
        assert blocks[1]["tool_use_id"] == "b"

    def test_only_final_message_marked(self):
        msgs = [
            {"role": "user", "content": "first"},
            {"role": "assistant", "content": "reply"},
            {"role": "user", "content": "second"},
        ]
        out = _messages_with_cache(msgs)
        assert out[0] is msgs[0] and out[1] is msgs[1]
        assert _count_cache_controls(out) == 1

    def test_never_mutates_input(self):
        msgs = [
            {"role": "user", "content": "q"},
            {"role": "user", "content": [{"type": "text", "text": "x"}]},
        ]
        snapshot = copy.deepcopy(msgs)
        _messages_with_cache(msgs)
        _messages_with_cache(msgs)
        assert msgs == snapshot

    def test_empty_string_and_empty_text_block_skipped(self):
        assert _messages_with_cache([{"role": "user", "content": ""}])[-1]["content"] == ""
        msgs = [{"role": "user", "content": [{"type": "text", "text": ""}]}]
        assert _count_cache_controls(_messages_with_cache(msgs)) == 0

    def test_sdk_object_blocks_skipped(self):
        sdk_block = SimpleNamespace(type="text", text="raw")
        msgs = [{"role": "assistant", "content": [sdk_block]}]
        assert _messages_with_cache(msgs) is msgs

    def test_empty_messages(self):
        assert _messages_with_cache([]) == []


class TestBuildRequest:
    def test_system_breakpoint_and_message_breakpoint(self):
        tools = [_DummyTool("a"), _DummyTool("b")]
        req = AnthropicAdapter()._build_request(
            "claude-x", "sys", [{"role": "user", "content": "hi"}], tools, 1024,
        )
        assert req["system"][0]["cache_control"] == {"type": "ephemeral"}
        assert all("cache_control" not in t for t in req["tools"])
        assert req["tool_choice"] == {"type": "auto"}
        assert _count_cache_controls(req) == 2  # API limit is 4

    def test_no_system_puts_breakpoint_on_last_tool(self):
        tools = [_DummyTool("a"), _DummyTool("b")]
        req = AnthropicAdapter()._build_request(
            "claude-x", "", [{"role": "user", "content": "hi"}], tools, 1024,
        )
        assert req["system"] == ""
        assert "cache_control" not in req["tools"][0]
        assert req["tools"][1]["cache_control"] == {"type": "ephemeral"}
        assert _count_cache_controls(req) == 2

    def test_no_tools(self):
        req = AnthropicAdapter()._build_request(
            "claude-x", "sys", [{"role": "user", "content": "hi"}], None, 1024,
        )
        assert "tools" not in req and "tool_choice" not in req

    def test_breakpoints_do_not_accumulate_across_steps(self):
        # Simulates the engine loop: same list grows, request rebuilt each step.
        adapter = AnthropicAdapter()
        messages: list[dict] = [{"role": "user", "content": "task"}]
        for i in range(6):
            req = adapter._build_request("claude-x", "sys", messages, [_DummyTool("t")], 1024)
            assert _count_cache_controls(req) == 2
            messages.append({"role": "assistant", "content": [{"type": "text", "text": f"step {i}"}]})
            messages.append({"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": str(i), "content": "r"},
            ]})
        assert _count_cache_controls(messages) == 0


# ── Usage parsing ────────────────────────────────────────────


class TestAnthropicUsage:
    def test_cache_tokens_added_to_input_total(self):
        usage = SimpleNamespace(
            input_tokens=100, output_tokens=50,
            cache_read_input_tokens=3000, cache_creation_input_tokens=500,
        )
        assert _usage_tokens(usage) == (3600, 50, 3000, 500)

    def test_missing_cache_fields(self):
        usage = SimpleNamespace(
            input_tokens=100, output_tokens=50,
            cache_read_input_tokens=None, cache_creation_input_tokens=None,
        )
        assert _usage_tokens(usage) == (100, 50, 0, 0)

    def test_old_usage_object_without_cache_attrs(self):
        usage = SimpleNamespace(input_tokens=7, output_tokens=3)
        assert _usage_tokens(usage) == (7, 3, 0, 0)


class TestOpenAIUsage:
    def test_cached_tokens_read(self):
        usage = SimpleNamespace(prompt_tokens_details=SimpleNamespace(cached_tokens=1024))
        assert _cached_prompt_tokens(usage) == 1024

    def test_missing_details(self):
        assert _cached_prompt_tokens(SimpleNamespace(prompt_tokens_details=None)) == 0
        assert _cached_prompt_tokens(SimpleNamespace()) == 0
        details = SimpleNamespace(cached_tokens=None)
        assert _cached_prompt_tokens(SimpleNamespace(prompt_tokens_details=details)) == 0


# ── Adapters end-to-end with fake SDK clients ────────────────


@pytest.mark.asyncio
class TestAdapterCalls:
    async def test_anthropic_call_sends_breakpoints_and_parses_cache(self, monkeypatch):
        captured: dict = {}

        async def create(**kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                content=[SimpleNamespace(type="text", text="done")],
                stop_reason="end_turn",
                usage=SimpleNamespace(
                    input_tokens=20, output_tokens=5,
                    cache_read_input_tokens=4000, cache_creation_input_tokens=0,
                ),
            )

        fake = SimpleNamespace(messages=SimpleNamespace(create=create))
        monkeypatch.setattr(anthropic_adapter, "_get_client", lambda: fake)
        messages = [{"role": "user", "content": "hi"}]

        resp = await AnthropicAdapter().call(
            model="claude-x", system_prompt="sys", messages=messages,
        )

        assert captured["system"][0]["cache_control"] == {"type": "ephemeral"}
        assert captured["messages"][-1]["content"][-1]["cache_control"] == {"type": "ephemeral"}
        assert messages == [{"role": "user", "content": "hi"}]  # caller's list untouched
        assert (resp.input_tokens, resp.cache_read_tokens, resp.cache_write_tokens) == (4020, 4000, 0)

    async def test_anthropic_stream_parses_cache(self, monkeypatch):
        final = SimpleNamespace(
            content=[SimpleNamespace(type="text", text="ab")],
            stop_reason="end_turn",
            usage=SimpleNamespace(
                input_tokens=10, output_tokens=2,
                cache_read_input_tokens=0, cache_creation_input_tokens=900,
            ),
        )

        class _Stream:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *exc):
                return False

            @property
            def text_stream(self):
                async def gen():
                    yield "a"
                    yield "b"
                return gen()

            async def get_final_message(self):
                return final

        captured: dict = {}

        def stream(**kwargs):
            captured.update(kwargs)
            return _Stream()

        fake = SimpleNamespace(messages=SimpleNamespace(stream=stream))
        monkeypatch.setattr(anthropic_adapter, "_get_client", lambda: fake)

        holder: list[LLMResponse] = []
        chunks = [
            e.text async for e in AnthropicAdapter().stream(
                model="claude-x", system_prompt="sys",
                messages=[{"role": "user", "content": "hi"}], response_holder=holder,
            )
        ]
        assert chunks == ["a", "b"]
        assert _count_cache_controls(captured) == 2
        assert (holder[0].input_tokens, holder[0].cache_write_tokens) == (910, 900)

    async def test_openai_call_parses_cached_tokens(self, monkeypatch):
        async def create(**kwargs):
            return SimpleNamespace(
                choices=[SimpleNamespace(
                    message=SimpleNamespace(content="ok", tool_calls=None),
                    finish_reason="stop",
                )],
                usage=SimpleNamespace(
                    prompt_tokens=2000, completion_tokens=10,
                    prompt_tokens_details=SimpleNamespace(cached_tokens=1536),
                ),
            )

        fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        monkeypatch.setattr(openai_adapter, "_get_client", lambda: fake)

        resp = await openai_adapter.OpenAIAdapter().call(
            model="gpt-x", system_prompt="sys", messages=[{"role": "user", "content": "hi"}],
        )
        # OpenAI already includes cached tokens in prompt_tokens — not added twice.
        assert (resp.input_tokens, resp.cache_read_tokens, resp.cache_write_tokens) == (2000, 1536, 0)

    async def test_google_call_parses_cached_tokens(self, monkeypatch):
        async def generate_content(**kwargs):
            return SimpleNamespace(
                candidates=[SimpleNamespace(
                    content=SimpleNamespace(parts=[SimpleNamespace(text="ok", function_call=None)]),
                    finish_reason="STOP",
                )],
                usage_metadata=SimpleNamespace(
                    prompt_token_count=3000, candidates_token_count=8,
                    cached_content_token_count=2048,
                ),
            )

        fake = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
        monkeypatch.setattr(google_adapter, "_get_client", lambda: fake)

        resp = await google_adapter.GoogleAdapter().call(
            model="gemini-x", system_prompt="sys", messages=[{"role": "user", "content": "hi"}],
        )
        assert (resp.input_tokens, resp.cache_read_tokens) == (3000, 2048)


# ── Cost estimation ──────────────────────────────────────────


def _info(provider: str, read: float | None = None, write: float | None = None) -> _ModelInfo:
    return _ModelInfo(
        model_id="m", provider=provider, credit_cost=1,
        input_price=3.0, output_price=15.0, is_free_tier=False,
        max_output_tokens=4096, cache_read_price=read, cache_write_price=write,
    )


class TestEstimateCost:
    def test_no_cache_matches_previous_formula(self):
        models = {"m": _info("anthropic")}
        expected = (1000 * 3.0 + 500 * 15.0) / 1_000_000
        assert estimate_cost("m", 1000, 500, models) == pytest.approx(expected)

    def test_anthropic_default_multipliers(self):
        models = {"m": _info("anthropic")}
        # 10k total: 6k read (0.1x), 2k write (1.25x), 2k uncached.
        cost = estimate_cost("m", 10_000, 0, models, cache_read_tokens=6000, cache_write_tokens=2000)
        expected = (2000 * 3.0 + 6000 * 0.3 + 2000 * 3.75) / 1_000_000
        assert cost == pytest.approx(expected)

    def test_openai_and_google_defaults_have_no_write_surcharge(self):
        for provider, read_mult in (("openai", 0.5), ("google", 0.25)):
            models = {"m": _info(provider)}
            cost = estimate_cost("m", 4000, 0, models, cache_read_tokens=3000)
            assert cost == pytest.approx((1000 * 3.0 + 3000 * 3.0 * read_mult) / 1_000_000)

    def test_explicit_db_prices_override_defaults(self):
        models = {"m": _info("openai", read=0.3, write=3.0)}
        cost = estimate_cost("m", 1000, 0, models, cache_read_tokens=500, cache_write_tokens=500)
        assert cost == pytest.approx((500 * 0.3 + 500 * 3.0) / 1_000_000)

    def test_unknown_provider_gets_no_discount(self):
        models = {"m": _info("mistral")}
        assert estimate_cost("m", 1000, 0, models, cache_read_tokens=1000) == pytest.approx(
            estimate_cost("m", 1000, 0, models)
        )

    def test_unknown_model_gets_no_discount(self):
        assert estimate_cost("nope", 1000, 0, {}, cache_read_tokens=1000) == pytest.approx(
            1000 * 3.0 / 1_000_000
        )

    def test_cache_counts_clamped_to_input(self):
        models = {"m": _info("anthropic")}
        # Bogus provider report (cached > total) must not go negative or over-count.
        cost = estimate_cost("m", 100, 0, models, cache_read_tokens=500, cache_write_tokens=500)
        assert cost == pytest.approx(100 * 0.3 / 1_000_000)
        assert estimate_cost("m", 100, 0, models, cache_read_tokens=-5) >= 0

    def test_caching_is_cheaper_for_multi_step_run(self):
        # The motivating case: 6 steps, 3k prefix, +1.5k per step.
        models = {"m": _info("anthropic")}
        sizes = [3000 + 1500 * k for k in range(6)]
        uncached = sum(estimate_cost("m", s, 0, models) for s in sizes)
        cached = estimate_cost("m", sizes[0], 0, models, cache_write_tokens=sizes[0]) + sum(
            estimate_cost("m", s, 0, models, cache_read_tokens=prev, cache_write_tokens=s - prev)
            for prev, s in zip(sizes, sizes[1:])
        )
        assert cached < uncached * 0.5


class TestPromptTokenMetrics:
    def test_never_raises(self):
        llm_router._record_prompt_token_metrics(
            "anthropic", "m", LLMResponse(text="", input_tokens=10, cache_read_tokens=5, cache_write_tokens=1),
        )
        llm_router._record_prompt_token_metrics("anthropic", "m", SimpleNamespace())  # malformed


# ── Past context placement ───────────────────────────────────


class TestPrependPastContext:
    def test_string_content(self):
        assert _prepend_past_context("<past_context>x</past_context>", "task") == (
            "<past_context>x</past_context>\n\ntask"
        )

    def test_multimodal_content_gets_leading_text_block(self):
        image = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "A"}}
        content = [{"type": "text", "text": "describe"}, image]
        out = _prepend_past_context("<past_context>x</past_context>", content)
        assert out[0] == {"type": "text", "text": "<past_context>x</past_context>"}
        assert out[1:] == content
        assert len(content) == 2  # input not mutated

    def test_policy_is_static_and_references_tags(self):
        assert "<past_context>" in _PAST_CONTEXT_POLICY
        assert "<system_instructions>" in _PAST_CONTEXT_POLICY
        assert "{" not in _PAST_CONTEXT_POLICY  # no per-run interpolation


# ── Chat history truncation (cache-stable boundaries) ────────


def _chat(n: int, size: int = 1000) -> list[dict]:
    return [
        {"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i}:" + "x" * size}
        for i in range(n)
    ]


class TestTruncateChatHistoryChunked:
    def test_short_history_untouched(self):
        h = _chat(6)
        assert truncate_chat_history(h) == h

    def test_keeps_at_least_recent_turns_full(self):
        for n in range(1, 60):
            out = truncate_chat_history(_chat(n))
            assert out[-min(n, _CHAT_RECENT_TURNS_FULL):] == _chat(n)[-min(n, _CHAT_RECENT_TURNS_FULL):]

    def test_compression_boundary_moves_in_chunks(self):
        # Between chunk boundaries, the processed prefix must be identical turn
        # to turn — that is what lets the provider reuse its prompt cache.
        prev = truncate_chat_history(_chat(_CHAT_RECENT_TURNS_FULL + 2))
        changes = 0
        for n in range(_CHAT_RECENT_TURNS_FULL + 4, _CHAT_RECENT_TURNS_FULL + 42, 2):
            cur = truncate_chat_history(_chat(n))
            if cur[: len(prev)] != prev:
                changes += 1
            prev = cur
        # 38 new messages → boundary may move at most ceil(38 / chunk) times
        assert 0 < changes <= -(-38 // _CHAT_COMPRESS_CHUNK)

    def test_over_budget_drops_whole_chunks_from_start(self):
        h = _chat(40, size=8000)  # ~2k tokens each → far over the 30k budget
        out = truncate_chat_history(h)
        dropped = len(h) - len(out)
        assert dropped % _CHAT_COMPRESS_CHUNK == 0
        assert engine.context._estimate_history_tokens(out) <= engine.context._CHAT_MAX_HISTORY_TOKENS
        assert out[-1] == h[-1]
        # Even drops keep user/assistant parity: history still starts on a user turn.
        assert out[0]["role"] == "user"

    def test_single_oversized_message_dropped_entirely(self):
        h = [{"role": "user", "content": "x" * 200_000}]
        assert truncate_chat_history(h) == []


def test_openai_gpt5_models_get_max_completion_tokens():
    """GPT-5.x reject max_tokens with a 400 (seen live 2026-11-23); older chat models keep it."""
    from app.core.providers.openai_adapter import _token_param
    assert _token_param("gpt-5.4-mini") == "max_completion_tokens"
    assert _token_param("gpt-5.1") == "max_completion_tokens"
    assert _token_param("o4-mini") == "max_completion_tokens"
    assert _token_param("gpt-4.1-mini") == "max_tokens"
    assert _token_param("gpt-4o") == "max_tokens"
    assert _token_param("gpt-3.5-turbo") == "max_tokens"


def test_openai_models_after_gpt5_get_max_completion_tokens_too():
    """GPT-6.x reject max_tokens as GPT-5 does (seen live 2026-11-23): a model
    not known to be old gets the new name."""
    from app.core.providers.openai_adapter import _token_param
    for model in ("gpt-6.2-sol", "gpt-6-luna", "gpt-6.2-astra", "gpt-6.1-terra", "gpt-7"):
        assert _token_param(model) == "max_completion_tokens", model
