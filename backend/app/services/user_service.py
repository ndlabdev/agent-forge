"""Service layer for user operations."""

import logging

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.oauth_account import OAuthAccount
from app.models.run import Run
from app.models.user import User

logger = logging.getLogger(__name__)


async def get_oauth_providers(db: AsyncSession, user_ids: list[str]) -> dict[str, list[str]]:
    """Batch-load oauth providers for a list of user IDs."""
    if not user_ids:
        return {}
    result = await db.execute(
        select(OAuthAccount.user_id, OAuthAccount.provider)
        .where(OAuthAccount.user_id.in_(user_ids))
    )
    providers: dict[str, list[str]] = {}
    for uid, provider in result.all():
        providers.setdefault(uid, []).append(provider)
    return providers


async def get_by_id(db: AsyncSession, user_id: str) -> User | None:
    """Fetch a user by ID."""
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


async def get_user_with_counts(db: AsyncSession, user_id: str) -> dict | None:
    """Fetch a user with agent and run counts."""
    user = await get_by_id(db, user_id)
    if not user:
        return None

    agent_count = await db.scalar(
        select(func.count()).where(Agent.user_id == user_id)
    )
    run_count = await db.scalar(
        select(func.count()).where(Run.user_id == user_id)
    )

    return {
        "user": user,
        "total_agents": agent_count or 0,
        "total_runs": run_count or 0,
    }


async def update_user(
    db: AsyncSession, user: User, updates: dict
) -> User:
    """Apply partial updates to a user.

    Args:
        db: Database session.
        user: The user to update.
        updates: Dict of field name → new value (only non-None).

    Returns:
        The updated user.
    """
    for field, value in updates.items():
        if hasattr(user, field):
            setattr(user, field, value)

    await db.flush()
    await db.refresh(user)
    return user
