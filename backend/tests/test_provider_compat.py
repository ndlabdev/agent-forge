"""Compatibility tests for the current model generation (Claude 5.5, Gemini 3.x).

- Gemini 3 attaches thought signatures to function-call parts; the streaming
  path must replay the original parts so the next turn isn't rejected.
- Claude 5.x safety classifiers can return stop_reason="refusal"; the adapter
  must surface it and the error must reach users as a clear safety message.
Provider SDK clients are faked — no network.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from google.genai import types

from app.core import llm_router
from app.core.providers import anthropic_adapter, google_adapter
from app.core.providers.anthropic_adapter import AnthropicAdapter
from app.core.providers.base import LLMResponse
from app.core.providers.errors import sanitize_error
from app.core.providers.google_adapter import GoogleAdapter, _append_streamed_part


def _chunk(*parts: types.Part, usage=None):
    return SimpleNamespace(
        candidates=[SimpleNamespace(content=SimpleNamespace(parts=list(parts)))],
        usage_metadata=usage,
    )


class TestAppendStreamedPart:
    def test_merges_plain_text_fragments(self):
        parts: list[types.Part] = []
        for t in ("Hel", "lo ", "world"):
            _append_streamed_part(parts, types.Part(text=t))
        assert len(parts) == 1 and parts[0].text == "Hello world"

    def test_signed_and_function_parts_kept_verbatim(self):
        parts: list[types.Part] = []
        call = types.Part(
            function_call=types.FunctionCall(name="web_search", args={"q": "x"}),
            thought_signature=b"sig-1",
        )
        signed_text = types.Part(text="tail", thought_signature=b"sig-2")
        _append_streamed_part(parts, types.Part(text="a"))
        _append_streamed_part(parts, call)
        _append_streamed_part(parts, types.Part(text="b"))
        _append_streamed_part(parts, signed_text)
        assert parts[1] is call and parts[3] is signed_text
        assert [p.text for p in parts] == ["a", None, "b", "tail"]

    def test_empty_fragments_dropped_but_signature_only_kept(self):
        parts: list[types.Part] = []
        _append_streamed_part(parts, types.Part(text=""))
        _append_streamed_part(parts, types.Part())
        sig_only = types.Part(thought_signature=b"sig")
        _append_streamed_part(parts, sig_only)
        assert parts == [sig_only]


@pytest.mark.asyncio
class TestGoogleStreamingReplay:
    async def test_function_call_signature_survives_round_trip(self, monkeypatch):
        call = types.Part(
            function_call=types.FunctionCall(name="calculator", args={"expr": "1+1"}),
            thought_signature=b"opaque-signature",
        )

        async def stream_gen():
            yield _chunk(types.Part(text="Let me "))
            yield _chunk(types.Part(text="compute."))
            yield _chunk(call, usage=SimpleNamespace(
                prompt_token_count=100, candidates_token_count=5, cached_content_token_count=0,
            ))

        async def generate_content_stream(**kwargs):
            return stream_gen()

        fake = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(
            generate_content_stream=generate_content_stream,
        )))
        monkeypatch.setattr(google_adapter, "_get_client", lambda: fake)

        adapter = GoogleAdapter()
        holder: list[LLMResponse] = []
        deltas = [
            e.text async for e in adapter.stream(
                model="gemini-3.8-flash", system_prompt="s",
                messages=[{"role": "user", "content": "q"}], response_holder=holder,
            )
        ]
        assert deltas == ["Let me ", "compute."]
        resp = holder[0]
        assert resp.stop_reason == "tool_use"
        assert [tc.name for tc in resp.tool_calls] == ["calculator"]

        replay = adapter.format_assistant_message(resp)
        assert replay["role"] == "model"
        fc_parts = [p for p in replay["parts"] if p.function_call]
        assert len(fc_parts) == 1
        assert fc_parts[0].thought_signature == b"opaque-signature"
        assert replay["parts"][0].text == "Let me compute."

        # And the replayed message converts cleanly into Gemini contents.
        contents = adapter._build_contents([{"role": "user", "content": "q"}, replay])
        assert contents[1].role == "model"
        assert contents[1].parts[-1].thought_signature == b"opaque-signature"

    async def test_empty_stream_falls_back_to_rebuilt_message(self, monkeypatch):
        async def stream_gen():
            yield SimpleNamespace(candidates=[], usage_metadata=None)

        async def generate_content_stream(**kwargs):
            return stream_gen()

        fake = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(
            generate_content_stream=generate_content_stream,
        )))
        monkeypatch.setattr(google_adapter, "_get_client", lambda: fake)

        holder: list[LLMResponse] = []
        async for _ in GoogleAdapter().stream(
            model="gemini-3.8-flash", system_prompt="s",
            messages=[{"role": "user", "content": "q"}], response_holder=holder,
        ):
            pass
        assert holder[0].raw_response is None
        assert GoogleAdapter().format_assistant_message(holder[0]) == {"role": "model", "parts": []}


@pytest.mark.asyncio
class TestAnthropicRefusal:
    async def test_call_surfaces_refusal(self, monkeypatch):
        async def create(**kwargs):
            return SimpleNamespace(
                content=[],
                stop_reason="refusal",
                usage=SimpleNamespace(input_tokens=50, output_tokens=0),
            )

        monkeypatch.setattr(
            anthropic_adapter, "_get_client",
            lambda: SimpleNamespace(messages=SimpleNamespace(create=create)),
        )
        resp = await AnthropicAdapter().call(
            model="claude-opus-5-5", system_prompt="s", messages=[{"role": "user", "content": "q"}],
        )
        assert resp.stop_reason == "refusal" and resp.text == ""

    async def test_unknown_stop_reasons_still_normalized(self, monkeypatch):
        async def create(**kwargs):
            return SimpleNamespace(
                content=[SimpleNamespace(type="text", text="ok")],
                stop_reason="stop_sequence",
                usage=SimpleNamespace(input_tokens=5, output_tokens=1),
            )

        monkeypatch.setattr(
            anthropic_adapter, "_get_client",
            lambda: SimpleNamespace(messages=SimpleNamespace(create=create)),
        )
        resp = await AnthropicAdapter().call(
            model="claude-sonnet-5-5", system_prompt="s", messages=[{"role": "user", "content": "q"}],
        )
        assert resp.stop_reason == "end_turn"

    async def test_thinking_blocks_ignored_in_text_and_replayed_unchanged(self, monkeypatch):
        thinking = SimpleNamespace(type="thinking", thinking="", signature="sig")
        tool_use = SimpleNamespace(type="tool_use", id="t1", name="calc", input={"x": 1})

        async def create(**kwargs):
            return SimpleNamespace(
                content=[thinking, tool_use],
                stop_reason="tool_use",
                usage=SimpleNamespace(input_tokens=5, output_tokens=1),
            )

        monkeypatch.setattr(
            anthropic_adapter, "_get_client",
            lambda: SimpleNamespace(messages=SimpleNamespace(create=create)),
        )
        adapter = AnthropicAdapter()
        resp = await adapter.call(
            model="claude-opus-5-5", system_prompt="s", messages=[{"role": "user", "content": "q"}],
        )
        assert resp.text == ""
        assert [tc.name for tc in resp.tool_calls] == ["calc"]
        # Preserved thinking: the assistant turn is echoed back block-for-block.
        assert adapter.format_assistant_message(resp)["content"] == [thinking, tool_use]


class TestRefusalErrorMessage:
    def test_engine_refusal_error_is_user_friendly(self):
        exc = RuntimeError("Model declined the request under its safety policy (stop_reason=refusal)")
        assert sanitize_error(exc) == "The AI model declined to respond due to content safety filters."


class TestCatalogDefaults:
    def test_free_default_and_fallback_map_point_at_current_models(self):
        assert llm_router._DEFAULT_FREE_MODEL == "gemini-3.5-flash-lite"
        for model_id, provider in {
            "claude-sonnet-5-5": "anthropic",
            "claude-opus-5-5": "anthropic",
            "gemini-3.5-flash-lite": "google",
            "gemini-3.8-flash": "google",
            # Deactivated rows must still resolve for historical agents.
            "claude-sonnet-4-6": "anthropic",
            "gemini-2.5-flash": "google",
        }.items():
            assert llm_router._FALLBACK_PROVIDER[model_id] == provider
