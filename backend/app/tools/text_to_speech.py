import asyncio
import logging
import uuid
from pathlib import Path
from typing import Any

import aiofiles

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
            return ToolResult(content="Error: OPENAI_API_KEY is not configured.", is_error=True)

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
            file_id = uuid.uuid4().hex[:12]
            storage_name = f"{file_id}_tts.{format}"
            dir_path = Path(settings.UPLOAD_DIR) / self._user_id / self._run_id
            await asyncio.to_thread(dir_path.mkdir, parents=True, exist_ok=True)
            file_path = dir_path / storage_name

            async with aiofiles.open(file_path, "wb") as f:
                await f.write(audio_bytes)

            return {
                "id": file_id,
                "filename": storage_name,
                "content_type": _FORMAT_CONTENT_TYPES.get(format, "application/octet-stream"),
                "size": len(audio_bytes),
                "storage_path": f"{self._user_id}/{self._run_id}/{storage_name}",
                "source": "tool",
            }
        except Exception:
            logger.warning("tts_save_failed run=%s", self._run_id, exc_info=True)
            return None
