"""Text-to-image generation behind one interface.

Providers:
- **openai** — GPT Image models (`gpt-image-2` by default). Returns base64
  image bytes; `gpt-image-2` and later accept any WIDTHxHEIGHT (multiples of
  16, aspect 1:3–3:1), earlier GPT Image models only the three standard sizes.
- **google** — Gemini image models (`gemini-3.1-flash-image` by default) via
  generateContent with an IMAGE response modality; one image per call.

Callers ask for an aspect ratio and a quality level; each provider maps them
to what its model supports. Providers are tried in IMAGE_GEN_PROVIDERS order
(those without an API key are skipped); a provider that is out of quota,
unauthorized or unavailable falls through to the next one. A prompt blocked by
a provider's safety system is not retried elsewhere — that is a refusal, not
an outage.

Image bytes are returned to the caller, never a provider URL (those expire).
The caller stores them (app.utils.storage.save_generated_file).
"""

from __future__ import annotations

import asyncio
import base64
import logging
import time
from dataclasses import dataclass, field

from app.config import get_settings

logger = logging.getLogger(__name__)

ASPECT_RATIOS = ("1:1", "3:2", "2:3", "4:3", "3:4", "16:9", "9:16")
QUALITIES = ("auto", "low", "medium", "high")
MAX_IMAGES_PER_CALL = 4

_REQUEST_TIMEOUT_SECONDS = 150

# gpt-image-2 and later: any size (multiples of 16, aspect 1:3–3:1).
_FREE_SIZES = {
    "1:1": "1024x1024", "3:2": "1536x1024", "2:3": "1024x1536",
    "4:3": "1280x960", "3:4": "960x1280", "16:9": "1536x864", "9:16": "864x1536",
}
# gpt-image-1 / -1-mini / -1.5: the three standard sizes only.
_STANDARD_SIZES = {
    "1:1": "1024x1024", "3:2": "1536x1024", "4:3": "1536x1024", "16:9": "1536x1024",
    "2:3": "1024x1536", "3:4": "1024x1536", "9:16": "1024x1536",
}
_OPENAI_FORMAT = "webp"  # ~5–10x smaller than PNG at visually lossless quality
_OPENAI_COMPRESSION = 90


class ImageGenError(Exception):
    """kind: "blocked" (safety refusal), "quota", "auth", "unavailable",
    "invalid" (bad request), "not_configured"."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


_FALLTHROUGH = {"quota", "auth", "unavailable"}


@dataclass
class GeneratedImage:
    data: bytes
    mime_type: str


@dataclass
class ImageResult:
    images: list[GeneratedImage]
    provider: str
    model: str
    size: str  # "WIDTHxHEIGHT" or the aspect ratio when the provider decides
    input_tokens: int = 0
    output_tokens: int = 0
    # Estimated USD (IMAGE_GEN_*_COST_PER_IMAGE × images) — providers don't
    # return a price, and per-token image prices change often.
    cost: float = 0.0
    note: str | None = None  # text the model returned alongside the image
    attempts: list[str] = field(default_factory=list)  # "provider: why it was skipped"


def _openai_size(model: str, aspect_ratio: str) -> str:
    free = model.startswith(("gpt-image-2", "gpt-image-3", "chatgpt-image"))
    return (_FREE_SIZES if free else _STANDARD_SIZES)[aspect_ratio]


async def _generate_openai(prompt: str, aspect_ratio: str, quality: str, n: int, api_key: str) -> ImageResult:
    import openai

    settings = get_settings()
    model = settings.IMAGE_GEN_OPENAI_MODEL
    size = _openai_size(model, aspect_ratio)
    client = openai.AsyncOpenAI(
        api_key=api_key, timeout=openai.Timeout(_REQUEST_TIMEOUT_SECONDS), max_retries=1,
    )
    try:
        resp = await client.images.generate(
            model=model, prompt=prompt, n=n, size=size, quality=quality,
            output_format=_OPENAI_FORMAT, output_compression=_OPENAI_COMPRESSION,
        )
    except openai.BadRequestError as exc:
        code = (getattr(exc, "code", None) or "").lower()
        if "moderation" in code or "safety" in code or "content_policy" in code:
            raise ImageGenError("blocked", "The image provider's safety system rejected this prompt.") from exc
        raise ImageGenError("invalid", f"OpenAI rejected the request: {exc.message}"[:300]) from exc
    except openai.RateLimitError as exc:
        raise ImageGenError("quota", "OpenAI rate limit or quota reached.") from exc
    except (openai.AuthenticationError, openai.PermissionDeniedError) as exc:
        raise ImageGenError("auth", f"OpenAI key cannot use {model}.") from exc
    except openai.NotFoundError as exc:
        raise ImageGenError("unavailable", f"OpenAI model {model} is not available.") from exc
    except (openai.APITimeoutError, openai.APIConnectionError, openai.InternalServerError) as exc:
        raise ImageGenError("unavailable", f"OpenAI image service unavailable ({type(exc).__name__}).") from exc
    finally:
        await client.close()

    images = [
        GeneratedImage(base64.b64decode(item.b64_json), f"image/{_OPENAI_FORMAT}")
        for item in resp.data or [] if item.b64_json
    ]
    if not images:
        raise ImageGenError("unavailable", "OpenAI returned no image.")
    usage = resp.usage
    return ImageResult(
        images=images, provider="openai", model=model, size=size,
        input_tokens=getattr(usage, "input_tokens", 0) or 0,
        output_tokens=getattr(usage, "output_tokens", 0) or 0,
        cost=settings.IMAGE_GEN_OPENAI_COST_PER_IMAGE * len(images),
        note=next((item.revised_prompt for item in resp.data if getattr(item, "revised_prompt", None)), None),
    )


_GOOGLE_BLOCK_REASONS = {"SAFETY", "IMAGE_SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"}


async def _generate_google_one(client, model: str, prompt: str, aspect_ratio: str):
    from google.genai import errors, types

    try:
        return await client.aio.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE"],
                image_config=types.ImageConfig(aspect_ratio=aspect_ratio),
            ),
        )
    except errors.ClientError as exc:
        if exc.code == 429:
            raise ImageGenError("quota", f"Gemini quota exhausted for {model} (the free tier has none for images).") from exc
        if exc.code in (401, 403):
            raise ImageGenError("auth", f"Google key cannot use {model}.") from exc
        if exc.code == 404:
            raise ImageGenError("unavailable", f"Gemini model {model} is not available.") from exc
        raise ImageGenError("invalid", f"Gemini rejected the request: {exc.message}"[:300]) from exc
    except errors.ServerError as exc:
        raise ImageGenError("unavailable", f"Gemini image service unavailable ({exc.code}).") from exc
    except (asyncio.TimeoutError, OSError) as exc:
        raise ImageGenError("unavailable", f"Gemini image service unreachable ({type(exc).__name__}).") from exc


async def _generate_google(prompt: str, aspect_ratio: str, quality: str, n: int, api_key: str) -> ImageResult:
    from google import genai
    from google.genai import types

    settings = get_settings()
    model = settings.IMAGE_GEN_GOOGLE_MODEL
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=_REQUEST_TIMEOUT_SECONDS * 1000),
    )
    responses = await asyncio.gather(
        *(_generate_google_one(client, model, prompt, aspect_ratio) for _ in range(n))
    )

    images: list[GeneratedImage] = []
    notes: list[str] = []
    blocked = False
    input_tokens = output_tokens = 0
    for resp in responses:
        usage = resp.usage_metadata
        if usage:
            input_tokens += usage.prompt_token_count or 0
            output_tokens += usage.candidates_token_count or 0
        if resp.prompt_feedback and resp.prompt_feedback.block_reason:
            blocked = True
            continue
        candidate = (resp.candidates or [None])[0]
        if candidate is None:
            continue
        reason = getattr(candidate.finish_reason, "name", str(candidate.finish_reason or ""))
        if reason in _GOOGLE_BLOCK_REASONS:
            blocked = True
        for part in (candidate.content.parts if candidate.content else None) or []:
            if part.inline_data and part.inline_data.data:
                images.append(GeneratedImage(part.inline_data.data, part.inline_data.mime_type or "image/png"))
            elif part.text:
                notes.append(part.text.strip())

    if not images:
        if blocked:
            raise ImageGenError("blocked", "The image provider's safety system rejected this prompt.")
        detail = f" Model said: {notes[0][:200]}" if notes else ""
        raise ImageGenError("unavailable", f"Gemini returned no image.{detail}")
    return ImageResult(
        images=images, provider="google", model=model, size=aspect_ratio,
        input_tokens=input_tokens, output_tokens=output_tokens,
        cost=settings.IMAGE_GEN_GOOGLE_COST_PER_IMAGE * len(images),
        note=notes[0][:500] if notes else None,
    )


_PROVIDERS = {"openai": _generate_openai, "google": _generate_google}


def configured_providers(keys: dict[str, str] | None = None) -> list[tuple[str, str]]:
    """(provider, api_key) in IMAGE_GEN_PROVIDERS order. *keys* — the user's
    own keys (BYOK) — replace the platform keys entirely: a BYOK user's images
    never fall back to keys the platform pays for."""
    settings = get_settings()
    available = keys if keys is not None else {
        "openai": settings.OPENAI_API_KEY, "google": settings.GOOGLE_API_KEY,
    }
    order = [p.strip().lower() for p in settings.IMAGE_GEN_PROVIDERS.split(",") if p.strip()]
    return [(p, available[p]) for p in order if p in _PROVIDERS and available.get(p)]


async def generate(
    prompt: str, *, aspect_ratio: str = "1:1", quality: str = "auto", n: int = 1,
    keys: dict[str, str] | None = None,
) -> ImageResult:
    """Generate *n* images with the platform keys, or only with *keys* (BYOK).
    Raises ImageGenError when no provider can."""
    from app.core.metrics import image_generation_duration_seconds, image_generations_total

    if aspect_ratio not in ASPECT_RATIOS:
        aspect_ratio = "1:1"
    if quality not in QUALITIES:
        quality = "auto"
    n = max(1, min(int(n or 1), MAX_IMAGES_PER_CALL))

    providers = configured_providers(keys)
    if not providers:
        raise ImageGenError(
            "not_configured",
            "Image generation is not configured: set OPENAI_API_KEY and/or GOOGLE_API_KEY "
            "(and IMAGE_GEN_PROVIDERS).",
        )

    attempts: list[str] = []
    last: ImageGenError | None = None
    for provider, api_key in providers:
        started = time.perf_counter()
        try:
            result = await _PROVIDERS[provider](prompt, aspect_ratio, quality, n, api_key)
        except ImageGenError as exc:
            image_generations_total.labels(provider=provider, outcome=exc.kind).inc()
            logger.warning("image_generation_failed provider=%s kind=%s", provider, exc.kind)
            attempts.append(f"{provider}: {exc}")
            last = exc
            if exc.kind in _FALLTHROUGH:
                continue
            raise
        image_generation_duration_seconds.labels(provider=provider).observe(time.perf_counter() - started)
        image_generations_total.labels(provider=provider, outcome="ok").inc(len(result.images))
        result.attempts = attempts
        return result

    assert last is not None
    if len(attempts) > 1:
        raise ImageGenError(last.kind, "No image provider could generate the image — " + "; ".join(attempts))
    raise last
