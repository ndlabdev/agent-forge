"""An agent's memory — and the walls around it (docs/MEMORY_UPGRADE_PLAN.md).

Until 2026-10-13 every successful run was copied into ``agent_memories`` and
recalled for whoever asked next, which carried one person's details to
another. Those copies are now ``kind = 'legacy'`` and never read.

What is recalled now:

- **notes** — written by the agent's owner, put in front of the model for
  everyone who talks to the agent. A person read and wrote each one.

Every read goes through ``recall``; nothing else in the code selects memory
rows for a prompt. A run of an agent with notes off, or with memory switched
off for the whole system (``MEMORY_ENABLED``), reads nothing — not even a query.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import embeddings
from app.models.agent import Agent
from app.models.agent_memory import AgentMemory

logger = logging.getLogger(__name__)

NOTES_PER_AGENT = 200
NOTE_CHARS = 1_000
PINNED_PER_AGENT = 5
# All notes go in while there are this few — no embedding needed to choose.
SMALL_SET = 8
# Otherwise: the pinned ones and the closest of the rest.
CLOSEST = 3
# The whole memory block in one prompt (≈ 600 tokens).
PROMPT_CHARS = 2_400


@dataclass
class Note:
    id: str
    content: str
    pinned: bool


def notes_on(agent: Agent) -> bool:
    """Whether a run of this agent reads its notes."""
    from app.config import get_settings
    return bool(get_settings().MEMORY_ENABLED and getattr(agent, "memory_notes", False) and not agent.pipeline)


async def recall(db: AsyncSession, agent: Agent, query_vector: list[float] | None) -> list[Note]:
    """The notes to put in front of the model for this run: all of them while
    there are few, otherwise the pinned ones and the closest of the rest."""
    if not notes_on(agent):
        return []
    scope = (AgentMemory.agent_id == agent.id, AgentMemory.kind == "note")
    count = (await db.execute(select(func.count()).select_from(AgentMemory).where(*scope))).scalar() or 0
    if count == 0:
        return []
    if count <= SMALL_SET:
        rows = (await db.execute(
            select(AgentMemory.id, AgentMemory.content, AgentMemory.pinned).where(*scope)
            .order_by(AgentMemory.pinned.desc(), AgentMemory.created_at)
        )).all()
    else:
        rows = list((await db.execute(
            select(AgentMemory.id, AgentMemory.content, AgentMemory.pinned).where(*scope, AgentMemory.pinned.is_(True))
            .order_by(AgentMemory.created_at).limit(PINNED_PER_AGENT)
        )).all())
        if query_vector:
            rows += (await db.execute(
                select(AgentMemory.id, AgentMemory.content, AgentMemory.pinned)
                .where(*scope, AgentMemory.pinned.is_(False), AgentMemory.embedding.is_not(None),
                       AgentMemory.embedding_model == embeddings.model_id())
                .order_by(AgentMemory.embedding.cosine_distance(query_vector))
                .limit(CLOSEST)
            )).all()
    return _within_budget([Note(id=r.id, content=r.content, pinned=r.pinned) for r in rows])


def _within_budget(notes: list[Note]) -> list[Note]:
    kept, used = [], 0
    for note in notes:
        if used + len(note.content) > PROMPT_CHARS:
            break
        kept.append(note)
        used += len(note.content)
    return kept


def format_for_prompt(notes: list[Note]) -> str:
    """The <agent_notes> block of <past_context>. Each note is escaped so a
    note can't close the block and pretend to be something else."""
    if not notes:
        return ""
    lines = ["<agent_notes>"]
    for note in notes:
        text = note.content.replace("<", "‹").replace(">", "›")
        lines.append(f"<note>{text}</note>")
    lines.append("</agent_notes>")
    return "\n".join(lines)


async def vector_of(text: str) -> tuple[list[float] | None, str | None]:
    """Best effort: a note without a vector is still used while the agent has
    few notes, and when it is pinned; the nightly reindex fills it in. Called
    before any row lock is taken — the provider can be slow."""
    try:
        return (await embeddings.embed([text], "document"))[0], embeddings.model_id()
    except Exception as exc:
        logger.warning("note_embed_failed err=%s", type(exc).__name__)
        return None, None
