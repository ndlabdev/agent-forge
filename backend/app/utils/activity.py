"""Recording a change on the Activity page (docs/ACTIVITY_PLAN.md)."""

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.activity import Activity

logger = logging.getLogger(__name__)


async def record_activity(
    db: AsyncSession,
    org_id: str | None,
    actor_id: str,
    event_type: str,
    target_type: str,
    summary: str,
    target_id: str | None = None,
    target_name: str | None = None,
    metadata: dict | None = None,
    agent_id: str | None = None,
) -> None:
    """Record a change in the space it happened in: an organization's
    (*org_id*, seen by its members) or the actor's own (None, seen by them).

    Never pass a secret's value, a document's text or a URL with a token in
    *metadata*: every member of the space reads it. Calls db.flush() but not
    commit — the change and its line are one transaction.
    """
    if agent_id is None and target_type == "agent":
        agent_id = target_id
    db.add(Activity(
        org_id=org_id,
        actor_id=actor_id,
        event_type=event_type,
        target_type=target_type,
        target_id=target_id,
        target_name=target_name[:200] if target_name else target_name,
        agent_id=agent_id,
        summary=summary[:500],
        metadata_=metadata,
    ))
    await db.flush()
