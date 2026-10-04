"""Learned Examples — dynamic few-shot from the agent's best runs.

Replaces fine-tuning's "learn from your best runs" without training: a run
the user marks as an example is stored as task → approach (condensed tool
trajectory) → answer. When a new task is similar, up to two examples are shown
to the model with an instruction to follow the approach, not copy the content.
Works on every provider and takes effect immediately.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import embeddings
from app.models.agent_example import AgentExample

logger = logging.getLogger(__name__)

MAX_EXAMPLES_PER_AGENT = 200
_MAX_RECALL = 2
_TASK_CHARS = 1_500
_ANSWER_CHARS = 2_000
_APPROACH_LINES = 8
_INPUT_CHARS = 120
_RESULT_CHARS = 160


def _short(value: Any, limit: int) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def approach_from_steps(steps: list[dict] | None) -> str | None:
    """Condense a run's tool calls into a few readable lines."""
    lines: list[str] = []
    for step in steps or []:
        for call in step.get("tool_calls") or []:
            name = call.get("name") or "tool"
            outcome = "error" if call.get("is_error") else _short(call.get("result", ""), _RESULT_CHARS)
            lines.append(f"- {name}({_short(call.get('input') or {}, _INPUT_CHARS)}) → {outcome}")
            if len(lines) == _APPROACH_LINES:
                return "\n".join(lines + ["- …"])
    return "\n".join(lines) or None


def build(task: str, steps: list[dict] | None, result: str) -> tuple[str, str | None, str]:
    return task[:_TASK_CHARS], approach_from_steps(steps), (result or "")[:_ANSWER_CHARS]


async def embed_example(example: AgentExample) -> None:
    """Best-effort: an example without a vector is kept but not recalled until
    `reindex_rag` embeds it."""
    try:
        example.embedding = (await embeddings.embed([example.task], "document"))[0]
        example.embedding_model = embeddings.model_id()
    except Exception as exc:
        logger.warning("example_embed_failed agent=%s err=%s", example.agent_id, type(exc).__name__)


async def recall(
    db: AsyncSession, agent_id: str, query_vector: list[float], n: int = _MAX_RECALL,
    exclude_task: str | None = None,
) -> list[AgentExample]:
    """Active examples whose task is close to the new one. *exclude_task*:
    leave out examples of exactly that task (a replay of a past task must not
    see that task's own answer)."""
    if not query_vector:
        return []
    from app.config import get_settings
    max_distance = get_settings().RAG_MAX_VECTOR_DISTANCE
    distance = AgentExample.embedding.cosine_distance(query_vector)
    return list(
        (
            await db.execute(
                select(AgentExample)
                .where(
                    AgentExample.agent_id == agent_id,
                    AgentExample.is_active.is_(True),
                    AgentExample.embedding.is_not(None),
                    AgentExample.embedding_model == embeddings.model_id(),
                    distance <= max_distance,
                    *([AgentExample.task != exclude_task] if exclude_task else []),
                )
                .order_by(distance)
                .limit(n)
            )
        ).scalars().all()
    )


def format_for_prompt(examples: list[AgentExample]) -> str:
    if not examples:
        return ""
    lines = [
        "<examples>",
        "Past tasks this agent handled well. Follow their approach and quality — "
        "do not copy their specific content or facts.",
    ]
    for i, ex in enumerate(examples, 1):
        lines.append(f'<example index="{i}">')
        lines.append(f"<task>{ex.task}</task>")
        if ex.approach:
            lines.append(f"<approach>\n{ex.approach}\n</approach>")
        lines.append(f"<answer>{ex.answer}</answer>")
        lines.append("</example>")
    lines.append("</examples>")
    return "\n".join(lines)
