"""image_generate — text-to-image via app.core.image_gen (OpenAI GPT Image or
Gemini image models, with provider fallback).

Images are stored as run attachments through the configured storage backend
(local volume / S3-R2), not as provider URLs (those expire within an hour),
so they stay viewable on the run page and in chat for the run's lifetime and
are deleted with the run. The model only gets a short text summary — image
bytes in the conversation would cost thousands of tokens for nothing.
"""

import logging
import re
import unicodedata
from typing import Any

from app.config import get_settings
from app.core import image_gen
from app.tools.base import Tool, ToolResult

logger = logging.getLogger(__name__)

_MAX_PROMPT_LENGTH = 4_000
_EXTENSIONS = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}


def _slug(prompt: str, max_words: int = 6) -> str:
    """'A red bicycle, flat style' → 'a-red-bicycle-flat-style' (ASCII, for file names)."""
    folded = unicodedata.normalize("NFKD", prompt.replace("đ", "d").replace("Đ", "D"))
    ascii_text = folded.encode("ascii", "ignore").decode().lower()
    words = re.findall(r"[a-z0-9]+", ascii_text)[:max_words]
    return "-".join(words)[:60] or "image"


class ImageGenerateTool(Tool):
    name = "image_generate"
    description = (
        "Generate images from a text description. The images are saved to the run and shown to "
        "the user automatically — describe what you made, but don't paste links or file paths."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "prompt": {
                "type": "string",
                "maxLength": _MAX_PROMPT_LENGTH,
                "description": (
                    "Detailed description: subject, style, composition, colors, lighting. "
                    "Put any text that must appear in the image in quotes."
                ),
            },
            "aspect_ratio": {
                "type": "string",
                "enum": list(image_gen.ASPECT_RATIOS),
                "description": "Default 1:1. 16:9 / 3:2 / 4:3 landscape, 9:16 / 2:3 / 3:4 portrait.",
            },
            "quality": {
                "type": "string",
                "enum": list(image_gen.QUALITIES),
                "description": "Default auto. low is faster and cheaper (drafts); high for final assets.",
            },
            "n": {
                "type": "integer",
                "minimum": 1,
                "maximum": image_gen.MAX_IMAGES_PER_CALL,
                "description": "Number of variations (default 1).",
            },
        },
        "required": ["prompt"],
    }
    # High-quality generations routinely take 30–90 s.
    timeout_seconds = 180

    def __init__(self) -> None:
        super().__init__()
        self._generated = 0

    async def _run(
        self,
        prompt: str = "",
        aspect_ratio: str = "1:1",
        quality: str = "auto",
        n: int = 1,
        **_: Any,
    ) -> ToolResult:
        prompt = (prompt or "").strip()
        if not prompt:
            return ToolResult(content="Error: 'prompt' is required.", is_error=True)
        if len(prompt) > _MAX_PROMPT_LENGTH:
            return ToolResult(content=f"Error: prompt exceeds {_MAX_PROMPT_LENGTH} characters.", is_error=True)
        if not (self._run_id and self._user_id):
            return ToolResult(content="Error: image generation needs a run to store images in.", is_error=True)

        limit = get_settings().IMAGE_GEN_MAX_PER_RUN
        remaining = limit - self._generated
        if remaining <= 0:
            return ToolResult(content=f"Error: image limit reached ({limit} per run).", is_error=True)
        n = max(1, min(int(n or 1), image_gen.MAX_IMAGES_PER_CALL, remaining))

        # Who pays: the user's own key (BYOK), or credits + the plan's daily cap.
        from app.core import image_billing
        try:
            auth = await image_billing.authorize(self._run_id, self._user_id, n, quality)
        except image_billing.ImageQuotaError as exc:
            return ToolResult(content=f"{exc} Tell the user; don't retry.", is_error=True)

        try:
            result = await image_gen.generate(
                prompt, aspect_ratio=aspect_ratio, quality=auth.quality, n=auth.n,
                keys=auth.byok_keys or None,
            )
        except image_gen.ImageGenError as exc:
            await image_billing.settle(auth, 0, None)
            if exc.kind == "blocked":
                return ToolResult(
                    content=f"{exc} Rephrase the request or tell the user it can't be generated.",
                    is_error=True,
                )
            return ToolResult(content=f"Image generation failed: {exc}", is_error=True)
        credits = await image_billing.settle(auth, len(result.images), result.provider)
        self._generated += len(result.images)

        from app.utils.storage import save_generated_file
        attachments: list[dict[str, Any]] = []
        base = _slug(prompt)
        for i, image in enumerate(result.images, 1):
            ext = _EXTENSIONS.get(image.mime_type, "png")
            name = f"{base}.{ext}" if len(result.images) == 1 else f"{base}-{i}.{ext}"
            try:
                attachments.append(
                    await save_generated_file(self._user_id, self._run_id, name, image.data, image.mime_type)
                )
            except Exception:
                logger.warning("image_save_failed run=%s", self._run_id, exc_info=True)

        usage = {
            "provider": result.provider,
            "model": result.model,
            "size": result.size,
            "images": len(result.images),
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "cost": round(result.cost, 6),
            "quality": auth.quality,
            "billing": "byok" if auth.byok else "credits",
            "credits": credits,
        }
        if not attachments:
            # Generated but not stored — our fault, so the user gets the credits
            # (and today's quota) back; the provider cost is still reported.
            auth.n = len(result.images)
            usage["credits"] = await image_billing.settle(auth, 0, result.provider)
            return ToolResult(
                content="Images were generated but could not be stored. Tell the user to try again later.",
                is_error=True,
                metadata={"cost": result.cost, "image_generation": usage},
            )

        names = ", ".join(a["filename"] for a in attachments)
        lines = [
            f"Generated {len(attachments)} image(s) with {result.model} ({result.size}): {names}. "
            "They are displayed to the user with your reply."
        ]
        if auth.note:
            lines.append(f"Note: {auth.note}.")
        if result.note:
            lines.append(f"Provider note: {result.note[:300]}")
        if result.attempts:
            lines.append("(Fallback used — " + "; ".join(result.attempts)[:300] + ")")
        return ToolResult(
            content="\n".join(lines),
            metadata={"attachments": attachments, "cost": result.cost, "image_generation": usage},
        )
