"""An agent's memory, as it is put in front of the model.

Until 2026-10-13 every successful run was copied here and recalled for
whoever asked next, which carried one person's details to another. That
copying is gone (docs/MEMORY_UPGRADE_PLAN.md); what remains of it in
``agent_memories`` is never recalled.
"""

import logging
from dataclasses import dataclass, field
from typing import Any


logger = logging.getLogger(__name__)

_MAX_MEMORY_CHARS = 500  # Truncate each memory in prompt to limit token waste


@dataclass
class Memory:
    content: str
    run_id: str
    # Cosine distance (0 = identical). Lower is more relevant.
    distance: float
    metadata: dict[str, Any] = field(default_factory=dict)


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
