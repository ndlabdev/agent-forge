"""Runtime resolver for prompt-library templates.

Reads a (template_id, version?) pair, applies caching, and returns the raw
content + variable schema. Used by the agent engine before render-time.

Cache layout (Redis, via response_cache):
- ``prompt:current:{template_id}`` → int (latest version number); 5 min TTL.
  Invalidated on metadata update or new-version creation.
- ``prompt:content:{template_id}:{version}`` → {"content": str, "variables": list};
  24h TTL. Version rows are immutable, so the value never goes stale.

If Redis is unavailable, the resolver still works — every call just hits the
DB (response_cache swallows errors). Worst case is a few extra reads.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.response_cache import cache_get, cache_set
from app.models.prompt_template import PromptTemplate, PromptTemplateVersion

logger = logging.getLogger(__name__)

_CURRENT_TTL = 300       # 5 min
_CONTENT_TTL = 86_400    # 24 h


class PromptResolveError(Exception):
    """Raised when the requested template/version cannot be resolved."""


async def _fetch_current_version(template_id: str, db: AsyncSession) -> int:
    row = (
        await db.execute(
            select(PromptTemplate.current_version, PromptTemplate.is_active).where(
                PromptTemplate.id == template_id,
            )
        )
    ).one_or_none()
    if not row:
        raise PromptResolveError(f"Template {template_id} not found")
    current_version, is_active = row
    if not is_active:
        raise PromptResolveError(f"Template {template_id} is inactive")
    return current_version


async def _fetch_version(
    template_id: str, version: int, db: AsyncSession,
) -> tuple[str, list[dict[str, Any]]]:
    row = (
        await db.execute(
            select(PromptTemplateVersion.content, PromptTemplateVersion.variables).where(
                PromptTemplateVersion.template_id == template_id,
                PromptTemplateVersion.version == version,
            )
        )
    ).one_or_none()
    if not row:
        raise PromptResolveError(f"Version {version} for {template_id} not found")
    return row[0], list(row[1] or [])


async def resolve(
    template_id: str,
    pinned_version: int | None,
    db: AsyncSession,
) -> tuple[str, list[dict[str, Any]], int]:
    """Return ``(content, variables, version)`` for the given template.

    *pinned_version* takes precedence; otherwise the template's
    ``current_version`` is resolved (with a short-TTL cache).
    """
    if pinned_version is not None:
        version = pinned_version
    else:
        cache_key = f"prompt:current:{template_id}"
        cached = await cache_get(cache_key)
        if cached is None:
            version = await _fetch_current_version(template_id, db)
            await cache_set(cache_key, version, ttl_seconds=_CURRENT_TTL)
        else:
            version = int(cached)

    content_key = f"prompt:content:{template_id}:{version}"
    cached_payload = await cache_get(content_key)
    if cached_payload is not None:
        return cached_payload["content"], list(cached_payload["variables"] or []), version

    content, variables = await _fetch_version(template_id, version, db)
    await cache_set(
        content_key,
        {"content": content, "variables": variables},
        ttl_seconds=_CONTENT_TTL,
    )
    return content, variables, version
