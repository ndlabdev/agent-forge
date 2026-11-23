"""Files sent with a message: text and PDFs read into the message, images as
image blocks, audio transcribed — within the limits of the user's tier."""
import asyncio
import base64
import logging
import time

from app.core import transcription

logger = logging.getLogger(__name__)


# Where the files' text starts in the message (guardrails check it: engine/core.py).
ATTACHED_MARK = "\n\n---\nAttached files:\n"

_TEXT_CONTENT_TYPES = {"text/plain", "text/csv", "text/markdown"}
_PDF_CONTENT_TYPE = "application/pdf"
# Keep in sync with storage._ALLOWED_EXTENSIONS, config.UPLOAD_ALLOWED_TYPES and
# the frontend UPLOAD_IMAGE_TYPES. Only formats that can actually be uploaded
# belong here — otherwise routing/token-estimation treats a type as an image
# that the upload layer can never produce.
IMAGE_CONTENT_TYPES = {"image/png", "image/jpeg", "image/webp"}
_MAX_PER_FILE_CHARS = 12_000
_MAX_TOTAL_ATTACHMENT_CHARS = 24_000

# Per-tier multi-modal limits. Free tier gets a taste; paid tiers unlock more.
TIER_IMAGE_LIMITS: dict[str, dict[str, int]] = {
    "free": {"max_images": 1, "max_image_size_mb": 5},
    "pro": {"max_images": 5, "max_image_size_mb": 10},
    "business": {"max_images": 10, "max_image_size_mb": 20},
}
_DEFAULT_IMAGE_LIMITS = TIER_IMAGE_LIMITS["free"]

# Conservative per-image input-token estimate (covers Claude/Gemini high-detail mode)
_IMAGE_INPUT_TOKENS_ESTIMATE = 2_000

# Audio is transcribed to text before reaching the LLM (see core.transcription),
# so it works with any agent model. Transcription has real cost, so the free
# tier is excluded — audio is a paid-tier capability.
AUDIO_CONTENT_TYPES = {
    "audio/mpeg", "audio/mp3", "audio/wav", "audio/x-wav",
    "audio/webm", "audio/mp4", "audio/x-m4a", "audio/m4a", "audio/ogg",
}
TIER_AUDIO_LIMITS: dict[str, dict[str, int]] = {
    "free": {"max_audio": 0, "max_audio_size_mb": 0},
    "pro": {"max_audio": 2, "max_audio_size_mb": 25},
    "business": {"max_audio": 5, "max_audio_size_mb": 25},
}
_DEFAULT_AUDIO_LIMITS = TIER_AUDIO_LIMITS["free"]
# Cap a single transcript so an hour-long recording can't dominate the context.
_MAX_TRANSCRIPT_CHARS = 16_000
# Transcription runs before the engine loop's timeout window, so bound the total
# time it can consume — otherwise many slow files could approach the Celery
# task soft-time-limit (600s) and get the whole run killed. See PRODUCTION_AUDIT.
_MAX_TOTAL_TRANSCRIPTION_SECONDS = 300.0


def get_image_limits(tier: str) -> dict[str, int]:
    return TIER_IMAGE_LIMITS.get(tier, _DEFAULT_IMAGE_LIMITS)


def get_audio_limits(tier: str) -> dict[str, int]:
    return TIER_AUDIO_LIMITS.get(tier, _DEFAULT_AUDIO_LIMITS)


def has_audio_attachments(attachments: list[dict] | None) -> bool:
    if not attachments:
        return False
    return any(att.get("content_type", "") in AUDIO_CONTENT_TYPES for att in attachments)


def has_image_attachments(attachments: list[dict] | None) -> bool:
    if not attachments:
        return False
    return any(att.get("content_type", "") in IMAGE_CONTENT_TYPES for att in attachments)


def estimate_image_tokens(attachments: list[dict] | None, tier: str = "free") -> int:
    """Conservative pre-flight estimate of input tokens used by image attachments."""
    if not attachments:
        return 0
    limit = get_image_limits(tier)["max_images"]
    image_count = sum(1 for a in attachments if a.get("content_type", "") in IMAGE_CONTENT_TYPES)
    return min(image_count, limit) * _IMAGE_INPUT_TOKENS_ESTIMATE


def _safe_filename_for_prompt(name: str) -> str:
    """Strip newlines/control chars so a malicious filename can't inject instructions."""
    return "".join(c for c in (name or "unknown") if c.isprintable() and c not in "\r\n")[:120]


def _encode_image_to_b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


async def _build_message_with_attachments(
    task: str, attachments: list[dict], tier: str = "free",
) -> str | list[dict]:
    """Build user message with file contents injected from disk.

    Returns a plain string when no images are attached. When images are present,
    returns Anthropic-style content blocks: a list of text/image dicts that the
    provider adapters know how to translate.

    Tier controls the max number of images included in the prompt. Excess
    images beyond the tier limit are skipped with a note (the upload endpoint
    rejects them earlier, but this is a defence-in-depth check).
    """
    from app.utils.storage import get_storage, read_pdf_file, read_text_file

    limits = get_image_limits(tier)
    max_images = limits["max_images"]
    max_audio = get_audio_limits(tier)["max_audio"]

    text_parts = [task, ATTACHED_MARK]
    image_blocks: list[dict] = []
    total_chars = 0
    image_count = 0
    audio_count = 0
    audio_seconds_used = 0.0

    for att in attachments:
        filename = _safe_filename_for_prompt(att.get("filename", "unknown"))
        content_type = att.get("content_type", "")
        storage_path = att.get("storage_path", "")

        if not storage_path:
            text_parts.append(f"\n### {filename}\n(file path missing)\n")
            continue

        try:
            if content_type in IMAGE_CONTENT_TYPES:
                if image_count >= max_images:
                    text_parts.append(
                        f"\n### {filename}\n(skipped — {tier} tier allows {max_images} image(s) per run)\n"
                    )
                    continue
                data = await get_storage().read_file(storage_path)
                # base64 of large images is CPU-bound; run off the event loop
                encoded = await asyncio.to_thread(_encode_image_to_b64, data)
                image_blocks.append({
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": content_type,
                        "data": encoded,
                    },
                })
                image_count += 1
                text_parts.append(f"\n### {filename}\n(image attached — see image block)\n")
                continue

            if content_type in AUDIO_CONTENT_TYPES:
                if audio_count >= max_audio:
                    text_parts.append(
                        f"\n### {filename}\n(skipped — '{tier}' tier allows {max_audio} audio file(s) per run)\n"
                    )
                    continue
                if not transcription.is_enabled():
                    text_parts.append(f"\n### {filename}\n(audio attached — transcription not configured)\n")
                    continue
                if audio_seconds_used >= _MAX_TOTAL_TRANSCRIPTION_SECONDS:
                    text_parts.append(f"\n### {filename}\n(audio attached — transcription time budget exceeded)\n")
                    continue
                try:
                    data = await get_storage().read_file(storage_path)
                    _t0 = time.monotonic()
                    transcript = await transcription.transcribe(data, filename)
                    audio_seconds_used += time.monotonic() - _t0
                except Exception as exc:
                    logger.warning("transcription_skip file=%s err=%s", filename, type(exc).__name__)
                    text_parts.append(f"\n### {filename}\n(audio attached — could not transcribe)\n")
                    continue
                if not transcript:
                    text_parts.append(f"\n### {filename}\n(audio attached — empty transcript)\n")
                    continue
                transcript = transcript[:_MAX_TRANSCRIPT_CHARS]
                total_chars += len(transcript)
                audio_count += 1
                text_parts.append(f"\n### {filename} (audio transcript)\n{transcript}\n")
                continue

            if total_chars >= _MAX_TOTAL_ATTACHMENT_CHARS:
                text_parts.append(f"\n### {filename}\n(skipped — total attachment size budget exceeded)\n")
                continue

            remaining = _MAX_TOTAL_ATTACHMENT_CHARS - total_chars
            per_file_limit = min(_MAX_PER_FILE_CHARS, remaining)

            if content_type in _TEXT_CONTENT_TYPES:
                content = await asyncio.to_thread(read_text_file, storage_path, per_file_limit)
                total_chars += len(content)
                text_parts.append(f"\n### {filename}\n```\n{content}\n```\n")
            elif content_type == _PDF_CONTENT_TYPE:
                content = await asyncio.to_thread(read_pdf_file, storage_path)
                if len(content) > per_file_limit:
                    content = content[:per_file_limit] + "\n...(truncated)"
                total_chars += len(content)
                text_parts.append(f"\n### {filename}\n{content}\n")
            else:
                size = att.get("size", 0)
                text_parts.append(f"\n### {filename}\n({content_type}, {size} bytes — binary file, content not shown)\n")
        except Exception as exc:
            logger.warning("Failed to read attachment %s: %s", filename, exc)
            text_parts.append(f"\n### {filename}\n(could not read file)\n")

    text_payload = "".join(text_parts)

    if not image_blocks:
        return text_payload

    # Multimodal: text first, then image blocks (Anthropic-style)
    return [{"type": "text", "text": text_payload}, *image_blocks]


def image_attachment_names(attachments: list[dict] | None) -> list[str]:
    """Return sanitized filenames of image attachments (for history placeholders)."""
    if not attachments:
        return []
    return [
        _safe_filename_for_prompt(a.get("filename", "image"))
        for a in attachments
        if a.get("content_type", "") in IMAGE_CONTENT_TYPES
    ]


async def build_history_image_blocks(
    attachments: list[dict] | None, max_images: int,
) -> list[dict]:
    """Read up to *max_images* image attachments and return Anthropic-style
    image blocks for replay in chat history.

    Unlike `_build_message_with_attachments`, this re-attaches images only — the
    turn's text is already carried by the stored message content, and non-image
    files were summarised in the prior assistant answer, so re-reading them would
    waste tokens. Missing/unreadable files are skipped (the file may have been
    deleted since the original turn).
    """
    if not attachments or max_images <= 0:
        return []

    from app.utils.storage import get_storage

    blocks: list[dict] = []
    for att in attachments:
        if len(blocks) >= max_images:
            break
        if att.get("content_type", "") not in IMAGE_CONTENT_TYPES:
            continue
        storage_path = att.get("storage_path", "")
        if not storage_path:
            continue
        try:
            data = await get_storage().read_file(storage_path)
            encoded = await asyncio.to_thread(_encode_image_to_b64, data)
        except Exception as exc:
            logger.warning("history_image_skip path=%s err=%s", storage_path, type(exc).__name__)
            continue
        blocks.append({
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": att.get("content_type", "image/png"),
                "data": encoded,
            },
        })
    return blocks
