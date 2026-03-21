import logging

from celery import Celery
from celery.signals import worker_shutting_down

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

celery_app = Celery(
    "agentforge",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    # Ack after task completes — ensures retry on worker crash
    task_acks_late=True,
    # Process one task at a time per worker (long-running tasks)
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    result_expires=3600,
    task_reject_on_worker_lost=True,
    task_soft_time_limit=600,
    task_time_limit=660,
    # Allow running tasks up to 30s to finish on shutdown
    worker_max_tasks_per_child=None,
    worker_shutdown_timeout=30,
    # Beat schedule — poll for due agent schedules every 60s
    beat_schedule={
        "process-due-schedules": {
            "task": "process_due_schedules",
            "schedule": 60.0,
        },
        "send-email-digests": {
            "task": "send_email_digests",
            "schedule": 3600.0,
        },
        "cleanup-orphan-uploads": {
            "task": "cleanup_orphan_uploads",
            "schedule": 3600.0,
        },
        "evaluate-alert-rules": {
            "task": "evaluate_alert_rules",
            "schedule": 120.0,
        },
        "poll-fine-tune-jobs": {
            "task": "poll_fine_tune_jobs",
            "schedule": 300.0,
        },
    },
)


@worker_shutting_down.connect
def on_worker_shutting_down(sig, how, exitcode, **kwargs):
    """Log when worker receives shutdown signal.

    In-flight tasks will complete (Celery's warm shutdown) because
    task_acks_late=True ensures they are re-queued if the worker
    is killed before completion.
    """
    logger.info("Celery worker shutting down (signal=%s, how=%s)", sig, how)
