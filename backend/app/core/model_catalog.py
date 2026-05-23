"""Fetch live model catalogs from LLM providers.

Used by the daily health check and weekly catalog poll to detect
deprecated IDs (in our DB but no longer listed) and newly-released IDs
(listed by the provider but missing from our DB).

Each fetcher is best-effort: if the provider key is missing or the API
errors out, we return None so the caller can skip that provider for the
current run instead of poisoning the catalog with phantom deletions.
"""

from __future__ import annotations

import logging
import re

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

_TIMEOUT = 15.0

# Catalog filter: keep production chat-completion frontier models only.
# Providers list dozens of preview/research/legacy/audio variants we don't
# want to surface as "new models for admin review" — that just spams the
# admin table. Heuristics tuned 2026-05 against the live catalogs.

_OPENAI_SNAPSHOT_RE = re.compile(r"-20\d{2}-\d{2}-\d{2}$")
_OPENAI_SKIP_KEYWORDS = (
    "audio", "realtime", "transcribe", "search", "preview",
    "instruct", "moderation", "embedding", "vision", "image", "tts",
)

_GOOGLE_SKIP_KEYWORDS = (
    "preview", "tts", "audio", "image", "embedding", "vision",
    "customtools", "research", "deep-research",
)


def _is_interesting_openai(model_id: str) -> bool:
    if model_id.startswith("gpt-3."):
        return False
    if model_id.startswith("gpt-4-"):  # gpt-4-turbo, gpt-4-0613 legacy
        return False
    if _OPENAI_SNAPSHOT_RE.search(model_id):  # gpt-4o-2024-08-06
        return False
    if any(kw in model_id for kw in _OPENAI_SKIP_KEYWORDS):
        return False
    return (
        model_id.startswith("gpt-4.")
        or model_id.startswith("gpt-5")
        or (model_id.startswith("o") and len(model_id) > 1 and model_id[1].isdigit())
    )


def _is_interesting_google(model_id: str) -> bool:
    if not model_id.startswith("gemini-"):
        return False
    if any(kw in model_id for kw in _GOOGLE_SKIP_KEYWORDS):
        return False
    # Keep only current production lines
    return any(
        model_id.startswith(p)
        for p in ("gemini-2.5-", "gemini-3-", "gemini-3.")
    )


def _is_interesting_anthropic(model_id: str) -> bool:
    # Anthropic only publishes Claude IDs on /v1/models; keep them all.
    return model_id.startswith("claude-")


async def fetch_anthropic_model_ids() -> set[str] | None:
    """GET https://api.anthropic.com/v1/models → set of model_id strings.

    Returns None if no API key is configured or the call fails.
    Excludes IDs whose `deprecated_at` is in the past (Anthropic continues
    to list deprecated models in the response with a flag; we treat them
    as not-live from this fetcher's perspective).
    """
    if not settings.ANTHROPIC_API_KEY:
        return None
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(
                "https://api.anthropic.com/v1/models",
                headers={
                    "x-api-key": settings.ANTHROPIC_API_KEY,
                    "anthropic-version": "2023-06-01",
                },
            )
        if resp.status_code != 200:
            logger.warning("anthropic_models_fetch_failed status=%d body=%s", resp.status_code, resp.text[:200])
            return None
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)
        live: set[str] = set()
        for m in resp.json().get("data", []):
            mid = m.get("id")
            if not mid or not _is_interesting_anthropic(mid):
                continue
            dep = m.get("deprecated_at") or m.get("deprecation_date")
            if dep:
                try:
                    when = datetime.fromisoformat(dep.replace("Z", "+00:00"))
                    if when <= now:
                        continue  # already deprecated upstream
                except ValueError:
                    pass  # unparseable — be permissive and include
            live.add(mid)
        return live
    except Exception:
        logger.warning("anthropic_models_fetch_error", exc_info=True)
        return None


async def fetch_openai_model_ids() -> set[str] | None:
    """GET https://api.openai.com/v1/models → set of model_id strings.

    OpenAI returns ALL fine-tunes etc. so we filter to canonical gpt-*/o*-mini
    ids only — fine-tune snapshots aren't in our catalog table.
    """
    if not settings.OPENAI_API_KEY:
        return None
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(
                "https://api.openai.com/v1/models",
                headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
            )
        if resp.status_code != 200:
            logger.warning("openai_models_fetch_failed status=%d body=%s", resp.status_code, resp.text[:200])
            return None
        ids = {m["id"] for m in resp.json().get("data", []) if "id" in m}
        return {i for i in ids if _is_interesting_openai(i)}
    except Exception:
        logger.warning("openai_models_fetch_error", exc_info=True)
        return None


async def fetch_google_model_ids() -> set[str] | None:
    """GET https://generativelanguage.googleapis.com/v1beta/models → ids.

    Google returns names as "models/gemini-2.5-flash" — we strip the prefix.
    """
    if not settings.GOOGLE_API_KEY:
        return None
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(
                "https://generativelanguage.googleapis.com/v1beta/models",
                params={"key": settings.GOOGLE_API_KEY},
            )
        if resp.status_code != 200:
            logger.warning("google_models_fetch_failed status=%d body=%s", resp.status_code, resp.text[:200])
            return None
        ids: set[str] = set()
        for m in resp.json().get("models", []):
            name = m.get("name", "")
            if not name.startswith("models/"):
                continue
            short = name[len("models/"):]
            methods = m.get("supportedGenerationMethods", [])
            if "generateContent" not in methods:
                continue
            if _is_interesting_google(short):
                ids.add(short)
        return ids
    except Exception:
        logger.warning("google_models_fetch_error", exc_info=True)
        return None


async def fetch_all_provider_catalogs() -> dict[str, set[str] | None]:
    """Fetch all three providers concurrently.

    Returns {"anthropic": set|None, "openai": set|None, "google": set|None}.
    None means "could not fetch — skip diff for this provider this run".
    """
    import asyncio

    anthropic, openai, google = await asyncio.gather(
        fetch_anthropic_model_ids(),
        fetch_openai_model_ids(),
        fetch_google_model_ids(),
    )
    return {"anthropic": anthropic, "openai": openai, "google": google}
