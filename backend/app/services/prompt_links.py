"""Agents linked to a Prompt Library prompt: finding them, detaching them.

Detaching an agent gives it, as its own instructions, the text its runs got
from the prompt (rendered with its values) — so it goes on working exactly as
before, and the change is a version in its History
(docs/PROMPT_LIBRARY_PLAN.md §7.3).
"""

from __future__ import annotations

import logging
from html import escape

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import agent_history
from app.models.agent import Agent
from app.models.notification import Notification
from app.models.prompt_template import PromptTemplate, PromptTemplateVersion
from app.services.prompt_render import PromptRenderError, render_prompt

logger = logging.getLogger(__name__)

# Agents one request detaches at most (deleting a prompt detaches them all).
MAX_DETACH = 500


def linked(template_id: str):
    """SQL condition on Agent: the live agents linked to *template_id*."""
    return (Agent.prompt_template_id == template_id) & Agent.is_active.is_(True)


async def instructions_of(db: AsyncSession, agent: Agent, template: PromptTemplate) -> str:
    """The text *agent*'s runs get from *template*: its pinned version (else
    the live one) with its values. If that can't be rendered (a required value
    missing — its runs already stop), the version's text as it is."""
    version = agent.prompt_version_pinned or template.current_version
    row = (await db.execute(select(PromptTemplateVersion.content, PromptTemplateVersion.variables).where(
        PromptTemplateVersion.template_id == template.id, PromptTemplateVersion.version == version))).one_or_none()
    if row is None:
        row = (await db.execute(select(PromptTemplateVersion.content, PromptTemplateVersion.variables).where(
            PromptTemplateVersion.template_id == template.id,
            PromptTemplateVersion.version == template.current_version))).one()
    try:
        return render_prompt(row.content, row.variables, agent.prompt_template_values or {})
    except PromptRenderError:
        return row.content


async def detach(db: AsyncSession, agent: Agent, template: PromptTemplate) -> None:
    """Make *template*'s text *agent*'s own instructions and unlink it (kept in
    its History). The caller commits."""
    await agent_history.lock(db, agent)
    if agent.prompt_template_id != template.id:
        return  # unlinked meanwhile
    text = await instructions_of(db, agent, template)
    await agent_history.keep_current(db, agent)
    agent.system_prompt = text
    agent.prompt_template_id = None
    agent.prompt_version_pinned = None
    agent.prompt_template_values = None


async def detach_all_for_delete(db: AsyncSession, template: PromptTemplate, actor_id: str) -> int:
    """Before *template* is deleted: detach every agent using it, and tell
    their managers (not *actor_id*) that its text is now the agent's own."""
    from app.core.agent_access import managers_of_many
    agents = list((await db.execute(select(Agent).where(linked(template.id)).limit(MAX_DETACH))).scalars().all())
    managers = await managers_of_many(db, agents)
    for agent in agents:
        await detach(db, agent, template)
        for user_id in managers.get(agent.id, []):
            if user_id == actor_id:
                continue
            db.add(Notification(
                user_id=user_id, agent_id=agent.id, event="prompt_detached",
                title=f"Prompt “{escape(template.name[:80])}” was deleted"[:200],
                body=(f"{escape(agent.name[:80])} used it. Its text is now the agent's own instructions, "
                      "so the agent works as before — see its Config tab (History has the change).")[:500]))
    logger.info("prompt_detached_all template=%s agents=%d", template.id, len(agents))
    return len(agents)
