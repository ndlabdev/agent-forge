"""Periodic clean-up: old checkpoints, memories, uploads, notifications, audit logs,
activity, widget records, and agents deleted long enough ago.
"""
import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, text

from app.config import get_settings
from app.models.run import Run
from app.workers.celery_app import celery_app
from app.workers.loop import run_async
from app.workers.tasks import infra

logger = logging.getLogger(__name__)
settings = get_settings()


@celery_app.task(name="prune_run_checkpoints", soft_time_limit=300, time_limit=360)
def prune_run_checkpoints_task() -> None:
    """Delete the saved step state of multi-step runs that ended a while ago."""
    async def _go() -> None:
        # No checkpoint tables → the engine was never used: nothing to prune,
        # and opening the checkpointer would create them.
        async with infra._get_session_factory()() as db:
            if (await db.execute(text("SELECT to_regclass('checkpoints')"))).scalar() is None:
                return
        from app.workers import pipeline_runner
        pruned = await pipeline_runner.prune_checkpoints()
        if pruned:
            logger.info("run_checkpoints_pruned threads=%d", pruned)
    run_async(_go())


@celery_app.task(name="prune_agent_memories", soft_time_limit=600, time_limit=660)
def prune_agent_memories_task() -> None:
    """Delete agent memory that has expired (core/memory.prune)."""
    async def _go() -> None:
        from app.core import memory
        async with infra._get_session_factory()() as db:
            gone = await memory.prune(db)
        if gone:
            logger.info("agent_memories_pruned %s", " ".join(f"{k}={n}" for k, n in sorted(gone.items())))
    run_async(_go())


@celery_app.task(
    name="cleanup_orphan_uploads",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def cleanup_orphan_uploads_task() -> None:
    """Remove orphaned upload directories — files stored for a run or A/B
    test that was never created (failed request). Hourly safety net."""
    run_async(_cleanup_orphan_uploads())


async def _cleanup_orphan_uploads() -> None:
    import os
    import shutil
    import time

    # Distributed lock — prevent concurrent cleanup from multiple workers
    redis_conn = await infra._get_redis()
    lock_key = "lock:cleanup_orphan_uploads"
    if not await redis_conn.set(lock_key, "1", nx=True, ex=120):
        logger.debug("Skipping cleanup_orphan_uploads — another instance holds the lock")
        return

    # Only true orphans: files uploaded for a run that was never
    # created — the upload endpoints store files before inserting the row, and
    # a failed request leaves them behind. Directories of existing runs hold
    # the run's attachments and generated files (images, audio, documents);
    # they live as long as the run and are removed with it (delete_run_files).
    # Long-lived storage (kb, avatar) and unknown names are never touched.
    def _stale_dirs() -> list[tuple[str, str]]:
        upload_dir = settings.UPLOAD_DIR
        if not os.path.exists(upload_dir):
            return []
        cutoff = time.time() - 3600  # older than 1 hour: the request is long over
        stale: list[tuple[str, str]] = []
        for user_dir in os.scandir(upload_dir):
            if not user_dir.is_dir():
                continue
            for run_dir in os.scandir(user_dir.path):
                if run_dir.is_dir() and run_dir.name not in ("kb", "avatar") \
                        and run_dir.stat().st_mtime < cutoff:
                    stale.append((run_dir.name, run_dir.path))
        return stale

    stale = await asyncio.to_thread(_stale_dirs)
    run_names = [name for name, _ in stale if not name.startswith("ab_")]
    async with infra._get_session_factory()() as db:
        live_runs = set((await db.execute(select(Run.id).where(Run.id.in_(run_names)))).scalars()) \
            if run_names else set()

    def _orphan(name: str) -> bool:
        if name.startswith("ab_"):
            return True  # attachments of A/B tests, which were removed
        try:
            uuid.UUID(name)
        except ValueError:
            return False  # not a run directory — leave it alone
        return name not in live_runs

    def _do_cleanup() -> int:
        cleaned = 0
        for name, path in stale:
            if _orphan(name):
                shutil.rmtree(path, ignore_errors=True)
                cleaned += 1
        return cleaned

    cleaned = await asyncio.to_thread(_do_cleanup)

    if cleaned:
        logger.info("cleanup_orphan_uploads removed=%d", cleaned)


_AUDIT_LOG_RETENTION_DAYS = 180


@celery_app.task(
    name="prune_notifications",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def prune_notifications_task() -> None:
    """Keep each person's newest 500 notifications, none older than 90 days
    (core/notify.py; docs/NOTIFICATIONS_PLAN.md Q6)."""
    run_async(_prune_notifications())


async def _prune_notifications() -> None:
    from app.core import notify
    redis_conn = await infra._get_redis()
    if not await redis_conn.set("lock:prune_notifications", "1", nx=True, ex=600):
        return
    try:
        async with infra._get_session_factory()() as db:
            gone = await notify.prune(db)
            await db.commit()
        if gone:
            logger.info("notifications_pruned count=%d", gone)
    finally:
        await redis_conn.delete("lock:prune_notifications")


@celery_app.task(
    name="prune_audit_logs",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def prune_audit_logs_task() -> None:
    """Delete audit-log entries older than the retention window. Audit logs are
    security telemetry — useful recent, pure cost forever — so they're capped by age."""
    run_async(_prune_audit_logs())


async def _prune_audit_logs() -> None:
    from app.models.audit_log import AuditLog

    # Distributed lock — only one worker prunes per cycle.
    redis_conn = await infra._get_redis()
    if not await redis_conn.set("lock:prune_audit_logs", "1", nx=True, ex=300):
        logger.debug("Skipping prune_audit_logs — another instance holds the lock")
        return

    cutoff = datetime.now(timezone.utc) - timedelta(days=_AUDIT_LOG_RETENTION_DAYS)
    async with infra._get_session_factory()() as db:
        result = await db.execute(
            delete(AuditLog).where(AuditLog.created_at < cutoff)
        )
        await db.commit()
        deleted = result.rowcount or 0

    if deleted:
        logger.info("prune_audit_logs removed=%d older_than_days=%d", deleted, _AUDIT_LOG_RETENTION_DAYS)


ACTIVITY_RETENTION_DAYS = 365   # docs/ACTIVITY_PLAN.md Q6


_ACTIVITY_PRUNE_BATCH = 5000


@celery_app.task(
    name="prune_activities",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def prune_activities_task() -> None:
    """The Activity page keeps a year of changes; older lines go."""
    run_async(_prune_activities())


async def _prune_activities() -> int:
    from app.models.activity import Activity

    redis_conn = await infra._get_redis()
    if not await redis_conn.set("lock:prune_activities", "1", nx=True, ex=600):
        logger.debug("Skipping prune_activities — another instance holds the lock")
        return 0
    cutoff = datetime.now(timezone.utc) - timedelta(days=ACTIVITY_RETENTION_DAYS)
    removed = 0
    async with infra._get_session_factory()() as db:
        while True:  # in batches: no long lock on a big table
            old = select(Activity.id).where(Activity.created_at < cutoff).limit(_ACTIVITY_PRUNE_BATCH)
            gone = (await db.execute(delete(Activity).where(Activity.id.in_(old.scalar_subquery())))).rowcount or 0
            await db.commit()
            removed += gone
            if gone < _ACTIVITY_PRUNE_BATCH:
                break
    if removed:
        logger.info("prune_activities removed=%d older_than_days=%d", removed, ACTIVITY_RETENTION_DAYS)
    return removed


@celery_app.task(
    name="prune_widget_records",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def prune_widget_records_task() -> None:
    """Widget visitors silent for 90 days, and widget day counts that old
    (core/widgets.prune). Conversations stay for the owner."""
    run_async(_prune_widget_records())


async def _prune_widget_records() -> None:
    from app.core import widgets
    redis_conn = await infra._get_redis()
    if not await redis_conn.set("lock:prune_widget_records", "1", nx=True, ex=300):
        return
    async with infra._get_session_factory()() as db:
        visitors, days = await widgets.prune(db)
        await db.commit()
    if visitors or days:
        logger.info("prune_widget_records visitors=%d days=%d", visitors, days)


@celery_app.task(name="purge_deleted_agents", soft_time_limit=600, time_limit=660)
def purge_deleted_agents_task() -> None:
    """Agents 30 days in the trash: their memory removed, no restoring
    (core/agent_trash, docs/AGENTS_UI_PLAN.md §7)."""
    run_async(_purge_deleted_agents())


async def _purge_deleted_agents() -> int:
    from app.core import agent_trash
    redis_conn = await infra._get_redis()
    if not await redis_conn.set("lock:purge_deleted_agents", "1", nx=True, ex=660):
        return 0
    try:
        async with infra._get_session_factory()() as db:
            purged = await agent_trash.purge_expired(db)
            await db.commit()
    finally:
        await redis_conn.delete("lock:purge_deleted_agents")
    if purged:
        logger.info("purge_deleted_agents purged=%d", purged)
    return purged
