"""Celery routing is by task *name*: every task has an explicit queue, and
agent work lands on agent_runs (the threads-pool worker)."""

import app.workers.model_lifecycle  # noqa: F401 — registers its tasks
import app.workers.tasks  # noqa: F401
from app.workers.celery_app import _QUEUES, celery_app


def _queue(name: str) -> str:
    return celery_app.amqp.router.route({}, name, args=(), kwargs={})["queue"].name


def test_every_task_is_routed_explicitly():
    registered = {n for n in celery_app.tasks if not n.startswith("celery.")}
    routed = {n for names in _QUEUES.values() for n in names}
    assert registered - routed == set(), "add new tasks to _QUEUES in celery_app.py"
    assert routed - registered == set(), "a route names a task that doesn't exist"


def test_routes_resolve_by_task_name():
    for name in ("run_agent", "resume_agent_run", "run_chat_message", "run_ab_test",
                 "app.workers.tasks.optimize_agent"):
        assert _queue(name) == "agent_runs", name
    assert _queue("send_email_digests") == "notifications"
    assert _queue("export_run_trace") == "notifications"
    assert _queue("reap_stuck_runs") == "maintenance"
    # A batch is advanced by short tasks that must not wait behind the runs they hand out.
    assert _queue("advance_batch") == "maintenance" and _queue("sweep_batches") == "maintenance"
    # So is an eval (its cases are ordinary runs on agent_runs); scoring may wait on an LLM judge.
    assert _queue("run_eval") == "maintenance" and _queue("sweep_eval_runs") == "maintenance"
    assert _queue("score_eval_case") == "default"
    assert _queue("process_kb_document") == "default"
