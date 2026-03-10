import base64
from typing import Any

from app.config import get_settings
from app.tools.base import Tool

settings = get_settings()

_MAX_TEXT_LENGTH = 4_096
_MAX_GENERATIONS_PER_RUN = 5
_ALLOWED_VOICES = ("alloy", "echo", "fable", "onyx", "nova", "shimmer")
_ALLOWED_FORMATS = ("mp3", "opus", "aac", "flac")


class TextToSpeechTool(Tool):
    name = "text_to_speech"
    description = (
        "Convert text to speech audio using OpenAI's TTS API. "
        "Returns a base64-encoded audio file. "
        "Requires OPENAI_API_KEY to be configured. "
        f"Max text length: {_MAX_TEXT_LENGTH} chars. "
        f"Available voices: {', '.join(_ALLOWED_VOICES)}. "
        f"Limited to {_MAX_GENERATIONS_PER_RUN} generations per run."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "text": {
                "type": "string",
                "description": f"Text to convert to speech (max {_MAX_TEXT_LENGTH} chars)",
            },
            "voice": {
                "type": "string",
                "enum": list(_ALLOWED_VOICES),
                "description": f"Voice to use. Options: {', '.join(_ALLOWED_VOICES)}. Default: alloy",
            },
            "format": {
                "type": "string",
                "enum": list(_ALLOWED_FORMATS),
                "description": "Audio format. Default: mp3",
            },
            "speed": {
                "type": "number",
                "description": "Speech speed multiplier (0.25 to 4.0). Default: 1.0",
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
    ) -> str:
        if not settings.OPENAI_API_KEY:
            return "Error: OPENAI_API_KEY is not configured. Set it in .env to enable text-to-speech."

        self._gen_count += 1
        if self._gen_count > _MAX_GENERATIONS_PER_RUN:
            return f"Error: TTS limit reached ({_MAX_GENERATIONS_PER_RUN} per run)"

        if len(text) > _MAX_TEXT_LENGTH:
            return f"Error: text exceeds {_MAX_TEXT_LENGTH} character limit"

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
            error_msg = resp.text[:200]
            return f"Error: TTS generation failed — HTTP {resp.status_code}: {error_msg}"

        audio_bytes = resp.content
        audio_b64 = base64.b64encode(audio_bytes).decode("ascii")
        size_kb = len(audio_bytes) / 1024

        return (
            f"Audio generated successfully ({self._gen_count}/{_MAX_GENERATIONS_PER_RUN} used)\n"
            f"Voice: {voice} | Format: {format} | Speed: {speed}x | Size: {size_kb:.1f}KB\n"
            f"Text length: {len(text)} chars\n\n"
            f"Base64 audio ({format}):\n{audio_b64}"
        )
