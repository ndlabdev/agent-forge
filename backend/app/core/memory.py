"""Agent run memory: past successful runs, embedded in Postgres (pgvector).

Each memory is one ``agent_memories`` row carrying its own vector, so deleting
a memory (or the agent) removes the vector with it — no external store to keep
in sync.
"""

import logging
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import embeddings
from app.models.agent_memory import AgentMemory

logger = logging.getLogger(__name__)

_MAX_RECALL = 3
_MAX_MEMORY_CHARS = 500  # Truncate each memory in prompt to limit token waste


@dataclass
class Memory:
    content: str
    run_id: str
    # Cosine distance (0 = identical). Lower is more relevant.
    distance: float
    metadata: dict[str, Any] = field(default_factory=dict)


def memory_content(task: str, result: str) -> str:
    return f"Task: {task[:300]}\n\nResult: {result[:500]}"


async def store(db: AsyncSession, agent_id: str, run_id: str, task: str, result: str) -> AgentMemory:
    """Stage a run memory (caller commits). Best-effort embedding: if the
    provider is unavailable the row is still kept (without a vector) so the
    audit trail is complete; it just won't be recalled until re-embedded."""
    content = memory_content(task, result)
    row = AgentMemory(agent_id=agent_id, run_id=run_id, content=content, memory_type="run")
    try:
        row.embedding = (await embeddings.embed([content], "document"))[0]
        row.embedding_model = embeddings.model_id()
    except Exception as exc:
        logger.warning("memory_embed_failed run=%s err=%s", run_id, type(exc).__name__)
    db.add(row)
    return row


async def recall(
    db: AsyncSession, agent_id: str, query_vector: list[float], n: int = _MAX_RECALL,
) -> list[Memory]:
    """Most similar past memories of this agent (same embedding model only),
    limited to ones close enough to be relevant — an unrelated "past
    experience" is noise in the prompt."""
    if not query_vector:
        return []
    from app.config import get_settings
    max_distance = get_settings().RAG_MAX_VECTOR_DISTANCE
    distance = AgentMemory.embedding.cosine_distance(query_vector).label("distance")
    rows = (
        await db.execute(
            select(AgentMemory.content, AgentMemory.run_id, distance)
            .where(
                AgentMemory.agent_id == agent_id,
                AgentMemory.embedding.is_not(None),
                AgentMemory.embedding_model == embeddings.model_id(),
                AgentMemory.embedding.cosine_distance(query_vector) <= max_distance,
            )
            .order_by(distance)
            .limit(n)
        )
    ).all()
    return [Memory(content=r.content, run_id=r.run_id or "", distance=float(r.distance)) for r in rows]


def format_for_prompt(memories: list[Memory]) -> str:
    """Format recalled memories for the <past_context> block.

    Uses XML-style delimiters to prevent prompt injection from memory content.
    """
    if not memories:
        return ""
    lines = ["<past_experience>"]
    for i, m in enumerate(memories, 1):
        content = m.content[:_MAX_MEMORY_CHARS]
        if len(m.content) > _MAX_MEMORY_CHARS:
            content += "..."
        lines.append(f"<memory index=\"{i}\">{content}</memory>")
    lines.append("</past_experience>")
    return "\n".join(lines)
