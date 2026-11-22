"""Work queued once a run has finished: storing what it taught the agent's memory,
exporting its trace.
"""
import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.run import Run
from app.workers.celery_app import celery_app
from app.workers.loop import run_async
from app.workers.tasks import infra

logger = logging.getLogger(__name__)


@celery_app.task(name="store_run_memory")
def store_run_memory_task(run_id: str) -> None:
    """Retired (2026-10-13): every finished run used to be copied into the
    agent's memory and recalled for whoever asked next — one person's details
    reached another. Kept registered only so messages already queued under
    this name are acknowledged instead of failing; it does nothing."""
    logger.info("store_run_memory_retired run=%s", run_id)


async def _queue_trace_export(db: AsyncSession, run: Run) -> None:
    try:
        from app.workers.trace_export import user_has_destinations
        if get_settings().OTEL_EXPORTER_OTLP_ENDPOINT or await user_has_destinations(db, run.user_id):
            await asyncio.to_thread(export_run_trace_task.delay, run.id)
    except Exception:
        logger.debug("trace_export_queue_failed run=%s", run.id, exc_info=True)


@celery_app.task(name="export_run_trace", soft_time_limit=120, time_limit=150)
def export_run_trace_task(run_id: str) -> None:
    """Send a finished run's trace (core/tracing.py). Failures are recorded on
    each destination, never retried in a loop."""
    async def _go() -> None:
        from app.workers.trace_export import export_run
        async with infra._get_session_factory()() as db:
            await export_run(db, run_id)
    run_async(_go())
