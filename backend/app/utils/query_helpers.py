VERSIONED_FIELDS: list[str] = [
    "name", "description", "system_prompt", "model_preference",
    "tools", "max_steps", "max_budget", "is_public",
    # A multi-step agent's steps (None for a single-step agent).
    "pipeline",
]


def escape_like(value: str) -> str:
    """Escape LIKE wildcards to prevent pattern injection."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
