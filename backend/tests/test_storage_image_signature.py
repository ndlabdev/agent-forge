"""Unit tests for image magic-byte verification in the storage layer.

Pure-logic tests — no DB, no filesystem. Upload MIME type and extension are
both client-supplied, so the signature check is the only server-side guarantee
that a payload labelled image/* actually is that image. See storage._verify_image_signature.
"""

from __future__ import annotations

from app.utils.storage import _verify_image_signature

_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
_JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
_WEBP = b"RIFF" + b"\x24\x00\x00\x00" + b"WEBP" + b"VP8 " + b"\x00" * 16
_BOGUS = b"not an image at all, just plain text bytes"


class TestValidImages:
    def test_png_signature_passes(self):
        assert _verify_image_signature(_PNG, "image/png") is True

    def test_jpeg_signature_passes(self):
        assert _verify_image_signature(_JPEG, "image/jpeg") is True

    def test_webp_signature_passes(self):
        assert _verify_image_signature(_WEBP, "image/webp") is True


class TestSpoofedImages:
    def test_text_labelled_png_rejected(self):
        assert _verify_image_signature(_BOGUS, "image/png") is False

    def test_jpeg_bytes_labelled_png_rejected(self):
        assert _verify_image_signature(_JPEG, "image/png") is False

    def test_png_bytes_labelled_jpeg_rejected(self):
        assert _verify_image_signature(_PNG, "image/jpeg") is False

    def test_riff_without_webp_marker_rejected(self):
        # RIFF container that is not WEBP (e.g. a WAV file) must not pass as webp.
        wav = b"RIFF" + b"\x24\x00\x00\x00" + b"WAVE" + b"\x00" * 16
        assert _verify_image_signature(wav, "image/webp") is False

    def test_truncated_webp_rejected(self):
        assert _verify_image_signature(b"RIFF", "image/webp") is False


class TestNonImagePassthrough:
    def test_pdf_passes_through(self):
        # Non-fingerprinted types are validated by the extension/MIME allowlist,
        # not here — the signature check must not block them.
        assert _verify_image_signature(b"%PDF-1.7", "application/pdf") is True

    def test_text_passes_through(self):
        assert _verify_image_signature(_BOGUS, "text/plain") is True

    def test_unknown_type_passes_through(self):
        assert _verify_image_signature(_BOGUS, "application/octet-stream") is True
