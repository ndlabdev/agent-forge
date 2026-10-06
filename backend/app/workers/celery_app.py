import logging

from celery import Celery
from celery.schedules import crontab
from celery.signals import worker_init, worker_process_init, worker_process_shutdown, worker_shutting_down

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


@worker_process_init.connect
def _init_worker(**_kwargs: object) -> None:
    """Initialize Sentry inside each forked worker process.

    Celery uses prefork by default, so init at module import time only sets
    up the parent — children need their own init. See PRODUCTION_AUDIT REL-7.
    """
    from app.core.sentry import init_sentry
    init_sentry("worker")


# ── Prometheus ───────────────────────────────────────────────────────────────
# LLM and RAG metrics are recorded inside the prefork children, so the worker
# runs prometheus_client in multiprocess mode: each child writes to files in
# PROMETHEUS_MULTIPROC_DIR (set in the environment before start, cleared by the
# container command) and the main process serves the aggregate on
# WORKER_METRICS_PORT. Both unset → no metrics endpoint.

@worker_init.connect
def _start_metrics_server(**_kwargs: object) -> None:
    import os
    port = os.environ.get("WORKER_METRICS_PORT")
    if not port or not os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        return
    from prometheus_client import CollectorRegistry, multiprocess, start_http_server
    registry = CollectorRegistry()
    multiprocess.MultiProcessCollector(registry)
    start_http_server(int(port), registry=registry)
    logger.info("worker_metrics_listening port=%s", port)


@worker_process_shutdown.connect
def _mark_metrics_process_dead(pid: int | None = None, **_kwargs: object) -> None:
    import os
    if pid and os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        from prometheus_client import multiprocess
        multiprocess.mark_process_dead(pid)

celery_app = Celery(
    "agentforge",
    broker=settings.REDIS_BROKER_URL or settings.REDIS_URL,
    backend=settings.REDIS_BROKER_URL or settings.REDIS_URL,
    include=["app.workers.tasks", "app.workers.model_lifecycle"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    # Task events for monitoring (celery-exporter: runtimes, successes, failures).
    worker_send_task_events=True,
    task_send_sent_event=True,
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
        # Daily at 03:33 UTC — prune audit-log entries past the retention window.
        "prune-audit-logs": {
            "task": "prune_audit_logs",
            "schedule": crontab(hour="3", minute="33"),
        },
        "reap-stuck-runs": {
            "task": "reap_stuck_runs",
            "schedule": 300.0,
        },
        # Expire overdue approvals of paused runs and resume decided ones.
        "process-paused-runs": {
            "task": "process_paused_runs",
            "schedule": 60.0,
        },
        # Scheduled analytics reports — fires 09:05 UTC; the task self-gates to
        # weekly (Mon) / monthly (1st) per each user's preference.
        "send-reports": {
            "task": "send_reports",
            "schedule": crontab(hour="9", minute="5"),
        },
        "evaluate-alert-rules": {
            "task": "evaluate_alert_rules",
            "schedule": 120.0,
        },
        # Daily at 03:17 UTC — odd minute to dodge top-of-hour spikes.
        "daily-model-health-check": {
            "task": "daily_model_health_check",
            "schedule": crontab(hour="3", minute="17"),
        },
        # Weekly Monday 03:42 UTC — slightly after the daily run.
        "weekly-model-catalog-poll": {
            "task": "weekly_model_catalog_poll",
            "schedule": crontab(hour="3", minute="42", day_of_week="1"),
        },
    },
)

# ---------------------------------------------------------------------------
# Task routing — direct tasks to dedicated queues for resource isolation
# ---------------------------------------------------------------------------
celery_app.conf.task_routes = {
    "app.workers.tasks.run_agent_task": {"queue": "agent_runs"},
    "app.workers.tasks.run_workflow_task": {"queue": "agent_runs"},
    "app.workers.tasks.run_eval_task": {"queue": "agent_runs"},
    "app.workers.tasks.send_email_digests": {"queue": "notifications"},
    "app.workers.tasks.send_webhook_delivery": {"queue": "notifications"},
    "app.workers.tasks.cleanup_orphan_uploads": {"queue": "maintenance"},
    "app.workers.tasks.prune_audit_logs": {"queue": "maintenance"},
    "app.workers.tasks.reap_stuck_runs": {"queue": "maintenance"},
    "app.workers.tasks.send_reports": {"queue": "notifications"},
    "app.workers.tasks.evaluate_alert_rules": {"queue": "maintenance"},
    "app.workers.tasks.process_due_schedules": {"queue": "maintenance"},
    "app.workers.model_lifecycle.daily_model_health_check": {"queue": "maintenance"},
    "app.workers.model_lifecycle.weekly_model_catalog_poll": {"queue": "maintenance"},
}

# Default queue for tasks not explicitly routed
celery_app.conf.task_default_queue = "default"

# Run separate workers per queue for isolation:
#   celery -A app.workers.celery_app worker -Q agent_runs -c 4 --hostname=agent@%h
#   celery -A app.workers.celery_app worker -Q notifications -c 2 --hostname=notify@%h
#   celery -A app.workers.celery_app worker -Q maintenance -c 1 --hostname=maint@%h
#   celery -A app.workers.celery_app worker -Q default -c 2 --hostname=default@%h


@worker_shutting_down.connect
def on_worker_shutting_down(sig: str, how: str, exitcode: int, **kwargs: object) -> None:
    """Log when worker receives shutdown signal.

    In-flight tasks will complete (Celery's warm shutdown) because
    task_acks_late=True ensures they are re-queued if the worker
    is killed before completion.
    """
    logger.info("Celery worker shutting down (signal=%s, how=%s)", sig, how)
