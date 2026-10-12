from sqlalchemy import and_, or_

VERSIONED_FIELDS: list[str] = [
    "name", "description", "system_prompt", "model_preference",
    "tools", "max_steps", "max_budget", "is_public",
    # A multi-step agent's steps (None for a single-step agent).
    "pipeline",
]


def escape_like(value: str) -> str:
    """Escape LIKE wildcards to prevent pattern injection."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def custom_tool_visibility_filter(model, *, user_id: str, org_id: str | None):
    """Build SQLAlchemy filter for custom tools visible to a user (personal + org).

    Args:
        model: The CustomTool model class.
        user_id: The current user's ID.
        org_id: The user's active org ID, or None.
    """
    if org_id:
        return and_(
            model.is_active.is_(True),
            or_(model.user_id == user_id, model.org_id == org_id),
        )
    return and_(model.user_id == user_id, model.is_active.is_(True))
