"""Unit tests for the model catalog fetchers + filters.

Pure-logic tests — no DB, no live HTTP. Filter heuristics are critical because
they decide whether the weekly catalog poll floods the admin table with
preview/legacy/audio variants we don't actually want.
"""

from __future__ import annotations

import pytest

from app.core.model_catalog import (
    _is_interesting_anthropic,
    _is_interesting_google,
    _is_interesting_openai,
)


class TestOpenAIFilter:
    @pytest.mark.parametrize("model_id", [
        "gpt-4.1-mini",
        "gpt-4.1-nano",
        "gpt-5",
        "gpt-5-mini",
        "gpt-5.4-mini",
        "gpt-5.1",
        "o1",
        "o3",
        "o3-mini",
        "o4-mini",
    ])
    def test_accepts_current_frontier(self, model_id: str) -> None:
        assert _is_interesting_openai(model_id) is True

    @pytest.mark.parametrize("model_id", [
        "gpt-3.5-turbo",          # legacy family
        "gpt-3.5-turbo-0125",
        "gpt-4-turbo",            # legacy
        "gpt-4-0613",
        "gpt-4o-2024-08-06",      # dated snapshot
        "gpt-5-2026-05-01",       # dated snapshot
        "gpt-4o-audio-preview",   # audio variant
        "gpt-4o-realtime-preview", # realtime
        "gpt-4o-transcribe",      # transcribe
        "gpt-4o-search-preview",  # search
        "text-embedding-3-small", # embedding
        "tts-1",                  # tts
        "dall-e-3",               # image
        "omni-moderation-latest", # moderation
        "gpt-3.5-turbo-instruct", # instruct
        "babbage-002",            # unrelated family
    ])
    def test_rejects_noise(self, model_id: str) -> None:
        assert _is_interesting_openai(model_id) is False


class TestGoogleFilter:
    @pytest.mark.parametrize("model_id", [
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
        "gemini-2.5-pro",
        "gemini-3-flash",
        "gemini-3.1-pro",
        "gemini-3.5-flash",
    ])
    def test_accepts_current_frontier(self, model_id: str) -> None:
        assert _is_interesting_google(model_id) is True

    @pytest.mark.parametrize("model_id", [
        "gemini-1.5-pro",                # too old
        "gemini-2.0-flash",               # too old
        "gemini-3-pro-preview",           # preview
        "gemini-2.5-pro-preview-tts",     # tts
        "gemini-2.5-flash-image",         # image
        "gemini-3.1-pro-preview-customtools",
        "gemma-4-31b-it",                 # gemma weights, separate offering
        "lyria-3-pro-preview",            # audio
        "nano-banana-pro-preview",
        "antigravity-preview-05-2026",
        "text-embedding-004",             # embedding
        "deep-research-pro-preview-12-2025",
    ])
    def test_rejects_noise(self, model_id: str) -> None:
        assert _is_interesting_google(model_id) is False


class TestAnthropicFilter:
    @pytest.mark.parametrize("model_id", [
        "claude-haiku-4-5-20251001",
        "claude-sonnet-4-6",
        "claude-opus-4-8",
        "claude-opus-4-7",
        "claude-opus-4-1-20250805",
    ])
    def test_accepts_all_claude(self, model_id: str) -> None:
        assert _is_interesting_anthropic(model_id) is True

    @pytest.mark.parametrize("model_id", [
        "gpt-4.1",
        "gemini-2.5-flash",
        "",
    ])
    def test_rejects_non_claude(self, model_id: str) -> None:
        assert _is_interesting_anthropic(model_id) is False
