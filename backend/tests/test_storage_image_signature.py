"""Unit tests for media magic-byte verification in the storage layer.

Pure-logic tests — no DB, no filesystem. Upload MIME type and extension are
both client-supplied, so the signature check is the only server-side guarantee
that a payload labelled image/* or audio/* actually is that media. See
storage._verify_media_signature.
"""

from __future__ import annotations

from app.utils.storage import _verify_media_signature

_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
_JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
_WEBP = b"RIFF" + b"\x24\x00\x00\x00" + b"WEBP" + b"VP8 " + b"\x00" * 16
_BOGUS = b"not an image at all, just plain text bytes"

# Audio fixtures
_MP3_ID3 = b"ID3\x04\x00\x00" + b"\x00" * 32
_MP3_FRAME = b"\xff\xfb\x90\x00" + b"\x00" * 32
_WAV = b"RIFF" + b"\x24\x00\x00\x00" + b"WAVE" + b"fmt " + b"\x00" * 16
_OGG = b"OggS\x00\x02" + b"\x00" * 32
_WEBM = b"\x1aE\xdf\xa3" + b"\x00" * 32
_M4A = b"\x00\x00\x00\x20" + b"ftyp" + b"M4A " + b"\x00" * 16


class TestValidImages:
    def test_png_signature_passes(self):
        assert _verify_media_signature(_PNG, "image/png") is True

    def test_jpeg_signature_passes(self):
        assert _verify_media_signature(_JPEG, "image/jpeg") is True

    def test_webp_signature_passes(self):
        assert _verify_media_signature(_WEBP, "image/webp") is True


class TestValidAudio:
    def test_mp3_id3_passes(self):
        assert _verify_media_signature(_MP3_ID3, "audio/mpeg") is True

    def test_mp3_frame_sync_passes(self):
        assert _verify_media_signature(_MP3_FRAME, "audio/mp3") is True

    def test_wav_passes(self):
        assert _verify_media_signature(_WAV, "audio/wav") is True

    def test_ogg_passes(self):
        assert _verify_media_signature(_OGG, "audio/ogg") is True

    def test_webm_passes(self):
        assert _verify_media_signature(_WEBM, "audio/webm") is True

    def test_m4a_passes(self):
        assert _verify_media_signature(_M4A, "audio/mp4") is True
        assert _verify_media_signature(_M4A, "audio/x-m4a") is True


class TestSpoofedImages:
    def test_text_labelled_png_rejected(self):
        assert _verify_media_signature(_BOGUS, "image/png") is False

    def test_jpeg_bytes_labelled_png_rejected(self):
        assert _verify_media_signature(_JPEG, "image/png") is False

    def test_png_bytes_labelled_jpeg_rejected(self):
        assert _verify_media_signature(_PNG, "image/jpeg") is False

    def test_riff_without_webp_marker_rejected(self):
        # RIFF container that is not WEBP (e.g. a WAV file) must not pass as webp.
        wav = b"RIFF" + b"\x24\x00\x00\x00" + b"WAVE" + b"\x00" * 16
        assert _verify_media_signature(wav, "image/webp") is False

    def test_truncated_webp_rejected(self):
        assert _verify_media_signature(b"RIFF", "image/webp") is False


class TestSpoofedAudio:
    def test_text_labelled_mp3_rejected(self):
        assert _verify_media_signature(_BOGUS, "audio/mpeg") is False

    def test_wav_bytes_labelled_ogg_rejected(self):
        assert _verify_media_signature(_WAV, "audio/ogg") is False

    def test_riff_without_wave_marker_rejected(self):
        # A WEBP RIFF must not pass as a WAV.
        assert _verify_media_signature(_WEBP, "audio/wav") is False

    def test_truncated_m4a_rejected(self):
        assert _verify_media_signature(b"\x00\x00\x00\x20fty", "audio/mp4") is False

    def test_image_labelled_webm_rejected(self):
        assert _verify_media_signature(_PNG, "audio/webm") is False


class TestNonMediaPassthrough:
    def test_pdf_passes_through(self):
        # Non-fingerprinted types are validated by the extension/MIME allowlist,
        # not here — the signature check must not block them.
        assert _verify_media_signature(b"%PDF-1.7", "application/pdf") is True

    def test_text_passes_through(self):
        assert _verify_media_signature(_BOGUS, "text/plain") is True

    def test_unknown_type_passes_through(self):
        assert _verify_media_signature(_BOGUS, "application/octet-stream") is True
