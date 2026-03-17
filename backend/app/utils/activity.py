"""Utility for recording org activity feed entries."""

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.org_activity import OrgActivity

logger = logging.getLogger(__name__)


async def record_activity(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    event_type: str,
    target_type: str,
    summary: str,
    target_id: str | None = None,
    target_name: str | None = None,
    metadata: dict | None = None,
) -> None:
    """Record an activity event visible to all org members.

    Calls db.flush() but not commit — the caller controls the transaction.
    """
    entry = OrgActivity(
        org_id=org_id,
        actor_id=actor_id,
        event_type=event_type,
        target_type=target_type,
        target_id=target_id,
        target_name=target_name,
        summary=summary,
        metadata_=metadata,
    )
    db.add(entry)
    await db.flush()
