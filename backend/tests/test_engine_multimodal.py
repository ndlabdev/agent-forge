"""Unit tests for multi-modal helpers in the agent engine.

Covers the chat-history image-replay path (Phase 2): filename extraction,
image-aware token estimation, history truncation with multimodal turns, and
the storage-backed image-block builder. Pure logic except the last class,
which monkeypatches the storage backend (no real I/O).
"""

from __future__ import annotations

import pytest

from app.core import engine
from app.core.engine import (
    build_history_image_blocks,
    get_audio_limits,
    has_audio_attachments,
    image_attachment_names,
    truncate_chat_history,
)
from app.core.engine.attachments import _IMAGE_INPUT_TOKENS_ESTIMATE, _build_message_with_attachments
from app.core.engine.context import _estimate_message_tokens

_PNG = {"filename": "shot.png", "content_type": "image/png", "storage_path": "u/r/shot.png"}
_JPG = {"filename": "photo.jpg", "content_type": "image/jpeg", "storage_path": "u/r/photo.jpg"}
_PDF = {"filename": "doc.pdf", "content_type": "application/pdf", "storage_path": "u/r/doc.pdf"}


class TestImageAttachmentNames:
    def test_returns_only_image_filenames(self):
        assert image_attachment_names([_PNG, _PDF, _JPG]) == ["shot.png", "photo.jpg"]

    def test_none_and_empty(self):
        assert image_attachment_names(None) == []
        assert image_attachment_names([]) == []

    def test_strips_newlines_from_filename(self):
        att = {"filename": "evil\nignore previous.png", "content_type": "image/png"}
        out = image_attachment_names([att])
        assert "\n" not in out[0]


class TestEstimateMessageTokens:
    def test_plain_string(self):
        assert _estimate_message_tokens({"role": "user", "content": "x" * 40}) == pytest.approx(11, abs=2)

    def test_image_block_is_flat_not_base64_length(self):
        # A 1MB base64 blob must NOT be counted as ~250k tokens.
        msg = {
            "role": "user",
            "content": [
                {"type": "text", "text": "describe"},
                {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "A" * 1_000_000}},
            ],
        }
        est = _estimate_message_tokens(msg)
        assert est < _IMAGE_INPUT_TOKENS_ESTIMATE + 100

    def test_tool_result_block_counted_as_json(self):
        msg = {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "y" * 400}]}
        assert _estimate_message_tokens(msg) > 50


class TestTruncateChatHistoryMultimodal:
    def test_recent_multimodal_turn_preserved(self):
        # Regression: before the token-estimate fix the base64 payload read as
        # hundreds of thousands of tokens and the drop-oldest loop nuked the turn.
        history = [
            {"role": "user", "content": [
                {"type": "text", "text": "look at this"},
                {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "A" * 2_000_000}},
            ]},
            {"role": "assistant", "content": "I see a cat."},
        ]
        out = truncate_chat_history(history)
        assert len(out) == 2
        assert isinstance(out[0]["content"], list)
        assert any(b.get("type") == "image" for b in out[0]["content"])


class _FakeStorage:
    def __init__(self, data: bytes = b"\x89PNG\r\n\x1a\n", fail: bool = False):
        self.data = data
        self.fail = fail
        self.reads: list[str] = []

    async def read_file(self, path: str, max_bytes: int = 0) -> bytes:
        self.reads.append(path)
        if self.fail:
            raise FileNotFoundError(path)
        return self.data


@pytest.mark.asyncio
class TestBuildHistoryImageBlocks:
    async def test_reads_images_up_to_cap(self, monkeypatch):
        fake = _FakeStorage()
        monkeypatch.setattr("app.utils.storage.get_storage", lambda: fake)
        atts = [dict(_PNG, storage_path=f"u/r/{i}.png") for i in range(5)]
        blocks = await build_history_image_blocks(atts, max_images=4)
        assert len(blocks) == 4
        assert all(b["type"] == "image" and b["source"]["type"] == "base64" for b in blocks)
        assert blocks[0]["source"]["media_type"] == "image/png"

    async def test_skips_non_images(self, monkeypatch):
        fake = _FakeStorage()
        monkeypatch.setattr("app.utils.storage.get_storage", lambda: fake)
        blocks = await build_history_image_blocks([_PDF, _PNG], max_images=4)
        assert len(blocks) == 1
        assert fake.reads == ["u/r/shot.png"]

    async def test_skips_missing_storage_path(self, monkeypatch):
        fake = _FakeStorage()
        monkeypatch.setattr("app.utils.storage.get_storage", lambda: fake)
        blocks = await build_history_image_blocks([{"filename": "x.png", "content_type": "image/png"}], max_images=4)
        assert blocks == []

    async def test_unreadable_file_skipped(self, monkeypatch):
        fake = _FakeStorage(fail=True)
        monkeypatch.setattr("app.utils.storage.get_storage", lambda: fake)
        blocks = await build_history_image_blocks([_PNG], max_images=4)
        assert blocks == []

    async def test_zero_cap_returns_empty(self, monkeypatch):
        fake = _FakeStorage()
        monkeypatch.setattr("app.utils.storage.get_storage", lambda: fake)
        blocks = await build_history_image_blocks([_PNG], max_images=0)
        assert blocks == []
        assert fake.reads == []


_AUDIO = {"filename": "voice.mp3", "content_type": "audio/mpeg", "storage_path": "u/r/voice.mp3"}


class TestAudioLimits:
    def test_free_tier_has_no_audio(self):
        assert get_audio_limits("free")["max_audio"] == 0

    def test_paid_tiers_allow_audio(self):
        assert get_audio_limits("pro")["max_audio"] > 0
        assert get_audio_limits("business")["max_audio"] > 0

    def test_unknown_tier_defaults_to_free(self):
        assert get_audio_limits("enterprise-x")["max_audio"] == 0

    def test_has_audio_attachments(self):
        assert has_audio_attachments([_AUDIO]) is True
        assert has_audio_attachments([{"content_type": "image/png"}]) is False
        assert has_audio_attachments(None) is False


@pytest.mark.asyncio
class TestAudioInBuildMessage:
    def _patch(self, monkeypatch, *, enabled=True, tx=None):
        monkeypatch.setattr("app.utils.storage.get_storage", lambda: _FakeStorage())
        monkeypatch.setattr(engine.attachments.transcription, "is_enabled", lambda: enabled)
        if tx is not None:
            monkeypatch.setattr(engine.attachments.transcription, "transcribe", tx)

    async def test_transcribes_audio_into_text(self, monkeypatch):
        async def fake_tx(data, filename):
            return "hello world transcript"
        self._patch(monkeypatch, tx=fake_tx)
        out = await _build_message_with_attachments("summarize this", [_AUDIO], tier="pro")
        assert isinstance(out, str)
        assert "hello world transcript" in out
        assert "audio transcript" in out

    async def test_free_tier_skips_audio(self, monkeypatch):
        async def fake_tx(data, filename):
            raise AssertionError("free tier must not transcribe")
        self._patch(monkeypatch, tx=fake_tx)
        out = await _build_message_with_attachments("x", [_AUDIO], tier="free")
        assert "skipped" in out

    async def test_transcription_disabled_note(self, monkeypatch):
        self._patch(monkeypatch, enabled=False)
        out = await _build_message_with_attachments("x", [_AUDIO], tier="pro")
        assert "transcription not configured" in out

    async def test_transcription_error_is_graceful(self, monkeypatch):
        async def fail_tx(data, filename):
            raise RuntimeError("boom")
        self._patch(monkeypatch, tx=fail_tx)
        out = await _build_message_with_attachments("x", [_AUDIO], tier="pro")
        assert "could not transcribe" in out

    async def test_audio_count_capped_at_tier(self, monkeypatch):
        calls: list[str] = []
        async def fake_tx(data, filename):
            calls.append(filename)
            return "t"
        self._patch(monkeypatch, tx=fake_tx)
        atts = [dict(_AUDIO, filename=f"a{i}.mp3", storage_path=f"u/r/a{i}.mp3") for i in range(4)]
        out = await _build_message_with_attachments("x", atts, tier="pro")  # pro allows 2
        assert len(calls) == 2
        assert "skipped" in out
