"""Audio transcription (speech-to-text) via OpenAI's transcription API.

Audio attachments are transcribed to text up front and injected into the agent
context as plain text. This keeps audio support provider-agnostic: the agent's
LLM (Anthropic / Google / OpenAI) never needs native audio capability, and the
token cost is predictable text rather than opaque audio tokens.

Transcription is enabled whenever OPENAI_API_KEY is configured. The HTTP call is
bounded by a timeout so a slow/large file can't stall the run indefinitely (the
preprocessing runs before the engine's main-loop timeout window).
"""

from __future__ import annotations

import io
import logging

import openai

from app.config import get_settings

logger = logging.getLogger(__name__)

# Bounds the up-front preprocessing per file. OpenAI caps input at 25MB.
_TRANSCRIPTION_TIMEOUT = 90.0

_client: openai.AsyncOpenAI | None = None


class TranscriptionError(Exception):
    """Raised when audio cannot be transcribed."""


def is_enabled() -> bool:
    """True when transcription is configured (platform OpenAI key present)."""
    return bool(get_settings().OPENAI_API_KEY)


def _get_client() -> openai.AsyncOpenAI:
    global _client
    if _client is None:
        settings = get_settings()
        if not settings.OPENAI_API_KEY:
            raise TranscriptionError("Transcription is not configured (OPENAI_API_KEY missing)")
        _client = openai.AsyncOpenAI(
            api_key=settings.OPENAI_API_KEY, timeout=_TRANSCRIPTION_TIMEOUT,
        )
    return _client


async def transcribe(data: bytes, filename: str) -> str:
    """Transcribe audio *data* to text.

    *filename* is forwarded so the OpenAI SDK can infer the audio format from
    the extension. Raises TranscriptionError on any failure.
    """
    settings = get_settings()
    client = _get_client()

    buf = io.BytesIO(data)
    # The SDK reads `.name` to determine the upload format (e.g. .mp3, .wav).
    buf.name = filename or "audio.mp3"

    try:
        resp = await client.audio.transcriptions.create(
            model=settings.TRANSCRIPTION_MODEL,
            file=buf,
            response_format="text",
        )
    except Exception as exc:
        logger.warning("transcription_failed file=%s err=%s", filename, type(exc).__name__)
        raise TranscriptionError(str(exc)) from exc

    # response_format="text" yields a bare string; defensively handle objects too.
    text = resp if isinstance(resp, str) else getattr(resp, "text", "")
    return text.strip()
