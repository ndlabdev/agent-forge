"""Startup/shutdown lifecycle hooks for API and Celery workers."""

import logging
from datetime import datetime, timezone

from sqlalchemy import update

from app.core.database import AsyncSessionFactory
from app.models.run import Run, RunStatus

logger = logging.getLogger(__name__)


async def recover_stale_runs() -> int:
    """Mark runs stuck in 'pending'/'running' from previous crashes as errors.

    Called on API startup. Returns the number of recovered runs. Runs paused
    on an approval (waiting_approval) hold no worker and are left alone — they
    resume from their snapshot once decided.
    """
    async with AsyncSessionFactory() as db:
        result = await db.execute(
            update(Run)
            .where(Run.status.in_(RunStatus.IN_PROGRESS))
            .values(
                status=RunStatus.ERROR,
                error_message="Server restarted while task was in progress",
                completed_at=datetime.now(timezone.utc),
            )
            .returning(Run.id)
        )
        stale_ids = result.scalars().all()
        await db.commit()

    count = len(stale_ids)
    if count:
        logger.warning("Recovered %d stale runs: %s", count, stale_ids[:10])
    return count
