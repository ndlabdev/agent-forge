"""The instructions a run of an agent linked to a Prompt Library prompt gets.

On every new run (workers/tasks.py, before credits are reserved):

- the prompt must still exist, be active, and be of the agent's scope
  (core/org_scope.usable_prompts) — checked against the database each run, so
  someone who leaves an organization stops running its prompt at once;
- the agent's pinned version, or else the prompt's live version, must be a
  released one;
- the agent's values must render it (required variables filled in).

Anything else is :class:`PromptUnavailable`: the run stops with that reason —
never another prompt in its place (docs/PROMPT_LIBRARY_PLAN.md §7.2).

A version's text is cached (``prompt:content:{template_id}:{version}``, 24 h):
only released versions are cached, and a released version never changes. If
Redis is unavailable every call reads the database (response_cache swallows
errors).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.org_scope import usable_prompts
from app.core.response_cache import cache_get, cache_set
from app.models.prompt_template import PromptTemplate, PromptTemplateVersion
from app.services.prompt_render import PromptRenderError, render_prompt

logger = logging.getLogger(__name__)

_CONTENT_TTL = 86_400    # 24 h

RELEASED = "released"
DRAFT = "draft"
# A deleted draft: hidden, never released, its number not given again.
DISCARDED = "discarded"


class PromptUnavailable(Exception):
    """The agent's prompt can't be used; *reason* says why (for the run's error
    and the owner's notification): deleted | inactive | out_of_scope |
    version_missing (no such released version) | render_failed."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message


@dataclass(frozen=True)
class ResolvedPrompt:
    text: str
    template_id: str
    version: int
    name: str


async def released_version(
    db: AsyncSession, template_id: str, version: int,
) -> tuple[str, list[dict[str, Any]]] | None:
    """(content, variables) of a released version, or None (no such version, or a draft)."""
    key = f"prompt:content:{template_id}:{version}"
    cached = await cache_get(key)
    if cached is not None:
        return cached["content"], list(cached["variables"] or [])
    row = (await db.execute(
        select(PromptTemplateVersion.content, PromptTemplateVersion.variables, PromptTemplateVersion.status)
        .where(PromptTemplateVersion.template_id == template_id, PromptTemplateVersion.version == version)
    )).one_or_none()
    if row is None or row.status != RELEASED:
        return None
    variables = list(row.variables or [])
    await cache_set(key, {"content": row.content, "variables": variables}, ttl_seconds=_CONTENT_TTL)
    return row.content, variables


async def for_agent(db: AsyncSession, agent) -> ResolvedPrompt | None:
    """The rendered instructions of *agent*'s linked prompt, or None when it
    has none (it uses its own). Raises PromptUnavailable."""
    template_id = getattr(agent, "prompt_template_id", None)
    if not template_id:
        return None
    row = (await db.execute(
        select(PromptTemplate.name, PromptTemplate.current_version, PromptTemplate.is_active,
               usable_prompts(agent.user_id, agent.org_id).label("usable"))
        .where(PromptTemplate.id == template_id)
    )).one_or_none()
    if row is None:
        raise PromptUnavailable("deleted", "The Prompt Library prompt this agent uses was deleted")
    name = row.name
    if not row.is_active:
        raise PromptUnavailable("inactive", f"The prompt \"{name}\" this agent uses is turned off")
    if not row.usable:
        raise PromptUnavailable(
            "out_of_scope",
            f"The prompt \"{name}\" isn't available to this agent: an organization's agent uses its "
            "organization's prompts, a personal agent its owner's own or those of an organization they're in")
    pinned = agent.prompt_version_pinned
    version = pinned if pinned is not None else row.current_version
    found = await released_version(db, template_id, version)
    if found is None:
        raise PromptUnavailable(
            "version_missing",
            f"Version {version} of the prompt \"{name}\" isn't released" if pinned is not None
            else f"The prompt \"{name}\" has no live version")
    content, variables = found
    try:
        text = render_prompt(content, variables, agent.prompt_template_values or {})
    except PromptRenderError as exc:
        raise PromptUnavailable("render_failed", f"The prompt \"{name}\" v{version}: {exc.message}") from exc
    return ResolvedPrompt(text=text, template_id=template_id, version=version, name=name)
