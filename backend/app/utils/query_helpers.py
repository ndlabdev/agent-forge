from typing import get_args

from app.schemas.agent import ValidTool

VALID_TOOLS: set[str] = set(get_args(ValidTool))

VERSIONED_FIELDS: list[str] = [
    "name", "description", "system_prompt", "model_preference",
    "tools", "max_steps", "max_budget", "is_public",
]


def escape_like(value: str) -> str:
    """Escape LIKE wildcards to prevent pattern injection."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
