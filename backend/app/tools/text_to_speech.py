import logging
from typing import Any

from app.config import get_settings
from app.tools.base import Tool, ToolResult

settings = get_settings()
logger = logging.getLogger(__name__)

_MAX_TEXT_LENGTH = 4_096
_MAX_GENERATIONS_PER_RUN = 5
_ALLOWED_VOICES = ("alloy", "echo", "fable", "onyx", "nova", "shimmer")
_ALLOWED_FORMATS = ("mp3", "opus", "aac", "flac")
_FORMAT_CONTENT_TYPES = {
    "mp3": "audio/mpeg",
    "opus": "audio/opus",
    "aac": "audio/aac",
    "flac": "audio/flac",
}


class TextToSpeechTool(Tool):
    name = "text_to_speech"
    description = "Convert text to speech audio."
    input_schema = {
        "type": "object",
        "properties": {
            "text": {
                "type": "string",
                "maxLength": _MAX_TEXT_LENGTH,
            },
            "voice": {
                "type": "string",
                "enum": list(_ALLOWED_VOICES),
            },
            "format": {
                "type": "string",
                "enum": list(_ALLOWED_FORMATS),
            },
            "speed": {
                "type": "number",
                "minimum": 0.25,
                "maximum": 4.0,
            },
        },
        "required": ["text"],
    }

    def __init__(self) -> None:
        super().__init__()
        self._gen_count = 0

    async def _run(
        self,
        text: str,
        voice: str = "alloy",
        format: str = "mp3",
        speed: float = 1.0,
        **kwargs: Any,
    ) -> ToolResult:
        if not settings.OPENAI_API_KEY:
            logger.warning("text_to_speech_unconfigured: OPENAI_API_KEY is empty")
            return ToolResult(content="Error: text-to-speech isn't available on this platform right now.", is_error=True)

        self._gen_count += 1
        if self._gen_count > _MAX_GENERATIONS_PER_RUN:
            return ToolResult(
                content=f"Error: TTS limit reached ({_MAX_GENERATIONS_PER_RUN} per run)",
                is_error=True,
            )

        if len(text) > _MAX_TEXT_LENGTH:
            return ToolResult(content=f"Error: text exceeds {_MAX_TEXT_LENGTH} chars", is_error=True)

        if voice not in _ALLOWED_VOICES:
            voice = "alloy"
        if format not in _ALLOWED_FORMATS:
            format = "mp3"
        speed = max(0.25, min(4.0, speed))

        import httpx

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                "https://api.openai.com/v1/audio/speech",
                headers={
                    "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "tts-1",
                    "input": text,
                    "voice": voice,
                    "response_format": format,
                    "speed": speed,
                },
            )

        if resp.status_code != 200:
            return ToolResult(
                content=f"TTS failed: HTTP {resp.status_code}: {resp.text[:200]}",
                is_error=True,
            )

        audio_bytes = resp.content
        size_kb = len(audio_bytes) / 1024

        # Save audio as an attachment; only a short summary goes back to the
        # LLM. A base64 dump would cost ~10–15k tokens per call and the LLM
        # can't process audio anyway — the file is downloadable instead.
        attachment = await self._save_audio(audio_bytes, format)
        if attachment is None:
            return ToolResult(
                content=f"Audio generated ({size_kb:.1f}KB {format}) but could not be stored.",
                is_error=True,
            )

        return ToolResult(
            content=f"Audio generated: {size_kb:.1f}KB {format}, voice={voice}, speed={speed}x. Available for download.",
            metadata={"attachment": attachment},
        )

    async def _save_audio(self, audio_bytes: bytes, format: str) -> dict[str, Any] | None:
        if not (self._run_id and self._user_id):
            return None
        try:
            from app.utils.storage import save_generated_file
            return await save_generated_file(
                self._user_id, self._run_id, f"speech.{format}", audio_bytes,
                _FORMAT_CONTENT_TYPES.get(format, "application/octet-stream"),
            )
        except Exception:
            logger.warning("tts_save_failed run=%s", self._run_id, exc_info=True)
            return None
