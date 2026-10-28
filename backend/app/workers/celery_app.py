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
        # Daily at 03:39 UTC — Activity lines older than a year (docs/ACTIVITY_PLAN.md Q6).
        "prune-activities": {
            "task": "prune_activities",
            "schedule": crontab(hour="3", minute="39"),
        },
        # Daily at 03:33 UTC — prune audit-log entries past the retention window.
        "prune-audit-logs": {
            "task": "prune_audit_logs",
            "schedule": crontab(hour="3", minute="33"),
        },
        "sweep-batches": {
            "task": "sweep_batches",
            "schedule": 60.0,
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
        # Runs of multi-step agents left without a worker → continue them.
        "resume-stale-pipeline-runs": {
            "task": "resume_stale_pipeline_runs",
            "schedule": 60.0,
        },
        # Daily at 03:51 UTC — drop the saved step state of long-finished runs.
        "prune-run-checkpoints": {
            "task": "prune_run_checkpoints",
            "schedule": crontab(hour="3", minute="51"),
        },
        # Daily at 04:07 UTC — agent memory past its expiry (saved runs from
        # before after 30 days; facts about a person 180 days after last use).
        # Every 2 minutes — evals whose worker died are picked up again.
        "sweep-eval-runs": {
            "task": "sweep_eval_runs",
            "schedule": 120.0,
        },
        # Every 2 minutes — webhook deliveries a lost task left; old ones dropped.
        "sweep-webhook-deliveries": {
            "task": "sweep_webhook_deliveries",
            "schedule": 120.0,
        },
        "prune-agent-memories": {
            "task": "prune_agent_memories",
            "schedule": crontab(hour="4", minute="7"),
        },
        "prune-widget-records": {
            "task": "prune_widget_records",
            "schedule": crontab(hour="4", minute="23"),
        },
        # Scheduled analytics reports — hourly at :05; the task sends each
        # person's at 9:05 in their own time zone, weekly (their Monday) or
        # monthly (their 1st).
        "send-reports": {
            "task": "send_reports",
            "schedule": crontab(minute="5"),
        },
        # Notifications: each person's newest 500, none older than 90 days.
        "prune-notifications": {
            "task": "prune_notifications",
            "schedule": crontab(hour="4", minute="41"),
        },
        "evaluate-alert-rules": {
            "task": "evaluate_alert_rules",
            "schedule": 120.0,
        },
        # Deleted agents 30 days in the trash: their memory goes (core/agent_trash).
        "purge-deleted-agents": {
            "task": "purge_deleted_agents",
            "schedule": crontab(hour="4", minute="23"),
        },
        # MCP servers agents use, each checked every 6 hours (tools/mcp/health.py).
        "check-mcp-servers": {
            "task": "check_mcp_servers",
            "schedule": crontab(minute="11"),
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
# Routes are matched on the task's registered *name* (name="run_agent"), not
# its module path — routing by path matched nothing and sent every task to
# "default". tests/test_celery_routing.py keeps this table complete.
_QUEUES = {
    # Agent work: long, mostly waiting on LLMs — served by the threads-pool
    # worker, many runs per process on one shared event loop (workers/loop.py).
    "agent_runs": [
        "run_agent", "resume_agent_run", "run_chat_message",
        "app.workers.tasks.optimize_agent",
    ],
    # Short outbound sends: never stuck behind a long run.
    "notifications": ["send_email_digests", "send_reports", "export_run_trace", "deliver_schedule_result",
                      "deliver_webhook"],
    "maintenance": [
        "cleanup_orphan_uploads", "prune_audit_logs", "prune_notifications", "reap_stuck_runs", "evaluate_alert_rules",
        "process_due_schedules", "process_paused_runs", "daily_model_health_check", "weekly_model_catalog_poll",
        "reindex_rag", "prune_run_checkpoints", "prune_agent_memories", "sweep_eval_runs", "resume_stale_pipeline_runs",
        # Batches: short nudges, never queued behind the long runs they hand out.
        "advance_batch", "sweep_batches",
        # Evals (workers/eval_runner.py): the same kind of short nudges.
        "run_eval", "auto_eval",
        "sweep_webhook_deliveries", "prune_widget_records", "check_mcp_servers", "purge_deleted_agents",
        "prune_activities",
    ],
    # Document ingestion (parsing, chunking, embeddings) and anything new.
    "default": ["process_kb_document", "store_run_memory", "score_eval_case"],
}
celery_app.conf.task_routes = {name: {"queue": queue} for queue, names in _QUEUES.items() for name in names}

# Default queue for tasks not explicitly routed
celery_app.conf.task_default_queue = "default"

# Workers per queue (docker-compose):
#   worker          -Q agent_runs -P threads -c $RUN_WORKER_CONCURRENCY   (shared event loop)
#   worker-default  -Q default,notifications,maintenance -c 2              (prefork)


@worker_shutting_down.connect
def on_worker_shutting_down(sig: str, how: str, exitcode: int, **kwargs: object) -> None:
    """Log when worker receives shutdown signal.

    In-flight tasks will complete (Celery's warm shutdown) because
    task_acks_late=True ensures they are re-queued if the worker
    is killed before completion.
    """
    logger.info("Celery worker shutting down (signal=%s, how=%s)", sig, how)
