"""Evals: running a suite, scoring its cases, the automatic eval of a new version,
and finishing an eval run (workers/eval_runner.py holds the logic).
"""
from datetime import datetime, timezone
from html import escape as html_escape
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import Notification
from app.models.run import Run
from app.workers.celery_app import celery_app
from app.workers.loop import run_async
from app.workers.tasks import infra

# workers/eval_runner.py: an eval's cases are its queue; these tasks only nudge it.


@celery_app.task(
    name="run_eval",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    soft_time_limit=30,
    time_limit=45,
)
def run_eval_task(eval_run_id: str) -> None:
    """Hand out the cases of an eval that may run now (or end it)."""
    from app.workers import eval_runner
    run_async(eval_runner.advance(eval_run_id))


@celery_app.task(
    name="score_eval_case",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    soft_time_limit=240,
    time_limit=270,
)
def score_eval_case_task(run_id: str) -> None:
    """Score the eval case whose run just ended (an LLM judge may take seconds)."""
    from app.workers import eval_runner
    run_async(eval_runner.score(run_id))


@celery_app.task(name="auto_eval", soft_time_limit=60, time_limit=90)
def auto_eval_task(agent_id: str, version: int) -> None:
    """Start the suites that run after every change to the agent."""
    from app.workers import eval_runner
    run_async(eval_runner.auto_run(agent_id, version))


@celery_app.task(name="sweep_eval_runs", soft_time_limit=110, time_limit=130)
def sweep_eval_runs_task() -> None:
    """Score cases whose run ended unnoticed, and advance evals nobody is advancing."""
    async def _go() -> None:
        redis_conn = await infra._get_redis()
        if not await redis_conn.set("lock:sweep_eval_runs", "1", nx=True, ex=110):
            return
        from app.workers import eval_runner
        await eval_runner.sweep()
    run_async(_go())


async def _finalize_eval_run(db: AsyncSession, eval_run: Any, total_cases: int, *,
                             interrupted: str | None = None) -> None:
    """Totals from the results that were saved, and how the eval ended:
    cancelled, failed (every case errored), partial (not every case ran — out
    of time, or *interrupted*), or completed."""
    from app.models.eval import EvalCaseResult, EvalRun, EvalStatus
    was_cancelled = (
        await db.execute(select(EvalRun.status).where(EvalRun.id == eval_run.id))
    ).scalar_one() == EvalStatus.CANCELLED
    result_rows = (
        await db.execute(
            select(EvalCaseResult.case_index, EvalCaseResult.passed, EvalCaseResult.score, EvalCaseResult.status,
                   EvalCaseResult.total_cost)
            .where(EvalCaseResult.eval_run_id == eval_run.id,
                   EvalCaseResult.status.in_(("success", "error", "timeout")))
        )
    ).all()
    scores = [r.score for r in result_rows if r.score is not None]
    any_success = any(r.status == "success" for r in result_rows)
    # Credits actually charged to the runs of this eval (resume-safe). A
    # multi-step agent's run costs nothing itself: what its steps cost is in Run.pipeline.
    case_runs = (
        await db.execute(
            select(Run.credits_used, Run.pipeline)
            .select_from(EvalCaseResult)
            .join(Run, EvalCaseResult.run_id == Run.id)
            .where(EvalCaseResult.eval_run_id == eval_run.id)  # every case run, scored or not: all were charged
        )
    ).all()
    # Counted per case: a case passes when every run of it passed, is flaky
    # when its runs disagree, and fails otherwise.
    by_case: dict[int, list[bool]] = {}
    for r in result_rows:
        by_case.setdefault(r.case_index, []).append(bool(r.passed))
    eval_run.passed = sum(1 for v in by_case.values() if all(v))
    eval_run.flaky = sum(1 for v in by_case.values() if any(v) and not all(v))
    eval_run.failed = sum(1 for v in by_case.values() if not any(v))
    eval_run.completed_cases = len(result_rows)
    eval_run.avg_score = round(sum(scores) / len(scores), 3) if scores else None
    eval_run.total_cost = round(sum(float(r.total_cost or 0) for r in result_rows), 6)
    eval_run.total_credits_used = int(sum((r.credits_used or 0) + int((r.pipeline or {}).get("credits") or 0)
                                          for r in case_runs))
    if was_cancelled:
        eval_run.status = EvalStatus.CANCELLED
    elif result_rows and not any_success:
        eval_run.status = EvalStatus.FAILED
        eval_run.error_message = interrupted or "All cases errored"
    elif len(result_rows) < total_cases:
        eval_run.status = EvalStatus.PARTIAL
        eval_run.error_message = interrupted or (
            f"{len(result_rows)} of {total_cases} case runs finished")
    elif interrupted and not result_rows:
        eval_run.status = EvalStatus.FAILED
        eval_run.error_message = interrupted
    else:
        eval_run.status = EvalStatus.COMPLETED
    eval_run.completed_at = datetime.now(timezone.utc)
    await db.commit()


def _notify_eval_ended(db: AsyncSession, eval_run: Any, suite_name: str, agent_id: str, regressed: int = 0) -> None:
    from app.models.eval import EvalStatus
    ok = eval_run.status == EvalStatus.COMPLETED and not regressed
    title = {EvalStatus.COMPLETED: "Eval run finished", EvalStatus.PARTIAL: "Eval run finished — not every case ran",
             EvalStatus.CANCELLED: "Eval run cancelled"}.get(eval_run.status, "Eval run failed")
    if regressed:
        title = f"Eval found {regressed} regression{'s' if regressed > 1 else ''}"
    if getattr(eval_run, "draft", None):
        # Nothing was saved: this tested settings the owner is still editing.
        title = title.replace("Eval run", "Test of unsaved changes").replace("Eval found", "Unsaved changes have")
    body = "Eval '%s': %d passed / %d failed" % (html_escape(suite_name[:100]), eval_run.passed, eval_run.failed)
    if getattr(eval_run, "flaky", 0):
        body += " / %d flaky" % eval_run.flaky
    if regressed:
        body += " — %d passed before and fail now" % regressed
    if getattr(eval_run, "draft", None):
        body += " (unsaved changes — nothing was saved)"
    db.add(Notification(
        user_id=eval_run.user_id, agent_id=agent_id,
        event="eval_complete" if ok else "eval_failed", title=title, body=body + ".",
    ))
