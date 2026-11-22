"""Celery tasks, one module per domain.

    agent_run      run_agent / resume_agent_run: one run end to end
    run_prepare    before the engine: claiming a paused run, a new run's preflight
    run_finish     after the engine: finishing, failing, pausing on an approval
    credits        what a run's tools charged, giving back a reservation
    notifications  usage alerts, a run's outcome, approvals waiting for someone
    webhooks       the callback after a run, deliveries and their retries
    run_followups  after a run: memory, trace export
    chat           run_chat_message: answering a chat message
    chat_history   the conversation given to the model, the answer written back
    recovery       runs to pick up: stuck, left behind, paused and decided
    retention      periodic clean-up of old records and files
    schedules      scheduled runs
    kb_ingest      knowledge base documents: ingesting, re-indexing
    reports        digest and report emails
    alerts         alert rules
    evals          evals (logic in workers/eval_runner.py)
    optimize       Auto-Optimize
    batches        batch runs (logic in workers/batch_runner.py)
    mcp_health     checking connected MCP servers
    infra          shared: DB sessions, Redis, publishing run events, the clock
    origins        run origins that limit a run (eval, widget) and what children inherit

Importing this package registers every task with Celery (celery_app's
`include`). Other packages use the tasks and the run origins from here; a
module's own helpers are imported from that module.
"""
from app.workers.tasks import (  # noqa: F401 — each module registers its tasks
    agent_run,
    alerts,
    batches,
    chat,
    chat_history,
    credits,
    evals,
    infra,
    kb_ingest,
    mcp_health,
    notifications,
    optimize,
    origins,
    recovery,
    reports,
    retention,
    run_finish,
    run_followups,
    run_prepare,
    schedules,
    webhooks,
)
from app.workers.tasks.agent_run import resume_agent_run_task, run_agent_task
from app.workers.tasks.alerts import evaluate_alert_rules_task
from app.workers.tasks.batches import advance_batch_task, sweep_batches_task
from app.workers.tasks.chat import run_chat_message_task
from app.workers.tasks.evals import auto_eval_task, run_eval_task, score_eval_case_task, sweep_eval_runs_task
from app.workers.tasks.kb_ingest import process_kb_document_task, reindex_rag_task
from app.workers.tasks.mcp_health import check_mcp_servers_task
from app.workers.tasks.optimize import optimize_agent_task
from app.workers.tasks.origins import EVAL_ORIGIN, WIDGET_ORIGIN, inherit_origin
from app.workers.tasks.recovery import process_paused_runs_task, reap_stuck_runs_task, resume_stale_pipeline_runs_task
from app.workers.tasks.reports import send_email_digests_task, send_reports_task
from app.workers.tasks.retention import (
    ACTIVITY_RETENTION_DAYS,
    cleanup_orphan_uploads_task,
    prune_activities_task,
    prune_agent_memories_task,
    prune_audit_logs_task,
    prune_notifications_task,
    prune_run_checkpoints_task,
    prune_widget_records_task,
    purge_deleted_agents_task,
)
from app.workers.tasks.run_followups import export_run_trace_task, store_run_memory_task
from app.workers.tasks.schedules import deliver_schedule_result_task, process_due_schedules
from app.workers.tasks.webhooks import deliver_webhook_task, sweep_webhook_deliveries_task

__all__ = [
    "ACTIVITY_RETENTION_DAYS",
    "EVAL_ORIGIN",
    "WIDGET_ORIGIN",
    "advance_batch_task",
    "auto_eval_task",
    "check_mcp_servers_task",
    "cleanup_orphan_uploads_task",
    "deliver_schedule_result_task",
    "deliver_webhook_task",
    "evaluate_alert_rules_task",
    "export_run_trace_task",
    "inherit_origin",
    "optimize_agent_task",
    "process_due_schedules",
    "process_kb_document_task",
    "process_paused_runs_task",
    "prune_activities_task",
    "prune_agent_memories_task",
    "prune_audit_logs_task",
    "prune_notifications_task",
    "prune_run_checkpoints_task",
    "prune_widget_records_task",
    "purge_deleted_agents_task",
    "reap_stuck_runs_task",
    "reindex_rag_task",
    "resume_agent_run_task",
    "resume_stale_pipeline_runs_task",
    "run_agent_task",
    "run_chat_message_task",
    "run_eval_task",
    "score_eval_case_task",
    "send_email_digests_task",
    "send_reports_task",
    "store_run_memory_task",
    "sweep_batches_task",
    "sweep_eval_runs_task",
    "sweep_webhook_deliveries_task",
]
