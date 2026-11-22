"""Runs that need picking up: multi-step runs left behind by a worker, runs stuck
running, paused runs whose approval was decided or expired.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

import redis.asyncio as aioredis
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.approval_request import ApprovalRequest, ApprovalStatus
from app.models.notification import Notification
from app.models.run import Run, RunStatus
from app.workers.celery_app import celery_app
from app.workers.loop import run_async
from app.workers.tasks import infra
from app.workers.tasks.agent_run import resume_agent_run_task
from app.workers.tasks.credits import _refund_run_reservation

logger = logging.getLogger(__name__)


@celery_app.task(
    name="resume_stale_pipeline_runs",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def resume_stale_pipeline_runs_task() -> None:
    """Re-enqueue runs of multi-step agents left without a worker."""
    async def _go() -> None:
        redis_conn = await infra._get_redis()
        if not await redis_conn.set("lock:resume_stale_pipeline_runs", "1", nx=True, ex=55):
            return
        # Checked here so a deployment without multi-step agents never loads the engine.
        async with infra._get_session_factory()() as db:
            any_pipeline = (await db.execute(
                select(Agent.id).where(Agent.pipeline.is_not(None)).limit(1))).first()
        if any_pipeline is None:
            return
        from app.workers import pipeline_runner
        await pipeline_runner.resume_stale(redis_conn)
    run_async(_go())


# Past the longest legitimate run: the eval batch (55-min hard limit) is the max;
# every other task type is killed by Celery far sooner. So any run still active
# beyond this is orphaned (its worker died) and safe to reclaim — regardless of
# type (normal, approval, eval/A-B/step/delegation child).
_STUCK_RUN_REAP_AFTER_SECONDS = 3900  # 65 min


# Grace after a pending approval's own timeout for the worker to resume and
# finalize the run before the reaper treats it as orphaned.
_APPROVAL_RESUME_GRACE_SECONDS = 900  # 15 min


# Past an inline approval's deadline its engine has stopped listening; this
# much later the sweep expires it if the engine (its worker gone) didn't.
_INLINE_APPROVAL_GRACE_SECONDS = 60


@celery_app.task(
    name="reap_stuck_runs",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def reap_stuck_runs_task() -> None:
    """Reclaim any run left PENDING/RUNNING by a dead worker (normal / approval /
    eval / A-B / step / delegation child). Marks them TIMEOUT and refunds any
    reserved credits. The threshold exceeds the longest legitimate run, so a live
    run is never touched."""
    run_async(_reap_stuck_runs())


async def _reap_stuck_runs() -> None:
    # Distributed lock — only one worker reaps at a time.
    redis_conn = await infra._get_redis()
    if not await redis_conn.set("lock:reap_stuck_runs", "1", nx=True, ex=120):
        logger.debug("Skipping reap_stuck_runs — another instance holds the lock")
        return

    cutoff = datetime.now(timezone.utc) - timedelta(seconds=_STUCK_RUN_REAP_AFTER_SECONDS)
    async with infra._get_session_factory()() as db:
        orphans = (
            await db.execute(
                select(Run)
                .where(
                    # Pending or running only — a paused (waiting_approval) run
                    # holds no worker; process_paused_runs owns those.
                    Run.status.in_(RunStatus.IN_PROGRESS),
                    # A resumed run restarts its clock (timeout_at is reset on
                    # resume), so an old run that was just resumed isn't reaped.
                    func.coalesce(Run.timeout_at, Run.created_at) < cutoff,
                )
                .limit(200)
            )
        ).scalars().all()

        if not orphans:
            return

        # Don't reap a run that is legitimately blocked waiting on a human
        # approval. A run with a still-pending approval whose own timeout — plus
        # a grace window for the worker to resume and finalize after expiry — has
        # not elapsed is alive, not orphaned. (Approval runs can extend their
        # engine deadline well past a normal run; see engine.py extra_timeout.)
        now = datetime.now(timezone.utc)
        run_ids = [r.id for r in orphans]
        live_approval_run_ids: set[str] = set()
        pending_approvals = (
            await db.execute(
                select(
                    ApprovalRequest.run_id,
                    ApprovalRequest.created_at,
                    ApprovalRequest.timeout_seconds,
                ).where(
                    ApprovalRequest.run_id.in_(run_ids),
                    ApprovalRequest.status == ApprovalStatus.PENDING,
                )
            )
        ).all()
        for ap_run_id, ap_created, ap_timeout in pending_approvals:
            deadline = ap_created + timedelta(
                seconds=(ap_timeout or 300) + _APPROVAL_RESUME_GRACE_SECONDS
            )
            if deadline > now:
                live_approval_run_ids.add(ap_run_id)
        orphans = [r for r in orphans if r.id not in live_approval_run_ids]
        if not orphans:
            return

        for run in orphans:
            # Refund a reservation if one was made (BYOK runs have none).
            await _refund_run_reservation(db, run)

            run.status = RunStatus.TIMEOUT
            run.resume_state = None
            run.error_message = "Run orphaned (worker ended); reclaimed by the stuck-run reaper"
            run.completed_at = datetime.now(timezone.utc)

        await db.commit()
        logger.warning("reaped_stuck_runs count=%d", len(orphans))
        # Whoever still watches one of them (the app, a widget) learns it ended.
        for run in orphans:
            try:
                await infra._publish(redis_conn, f"run:{run.id}", "done",
                               {"status": RunStatus.TIMEOUT, "result": run.error_message})
            except Exception:
                logger.warning("reaped_run_done_not_sent run=%s", run.id, exc_info=True)


@celery_app.task(
    name="process_paused_runs",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def process_paused_runs_task() -> None:
    """Expire overdue approvals of paused runs and (re-)enqueue the resume of
    every paused run whose approval is no longer pending. The second part also
    recovers a decision whose resume task was lost (broker restart etc.)."""
    run_async(_process_paused_runs())


async def _process_paused_runs() -> None:
    redis_conn = await infra._get_redis()
    if not await redis_conn.set("lock:process_paused_runs", "1", nx=True, ex=55):
        logger.debug("Skipping process_paused_runs — another instance holds the lock")
        return

    async with infra._get_session_factory()() as db:
        paused_run_ids = select(Run.id).where(Run.status == RunStatus.WAITING_APPROVAL)
        ended_run_ids = select(Run.id).where(Run.status.in_(RunStatus.TERMINAL))
        deadline = ApprovalRequest.created_at + func.make_interval(
            0, 0, 0, 0, 0, 0, ApprovalRequest.timeout_seconds)

        # 1. Expire overdue approvals of paused runs. An inline (non-suspending)
        #    wait expires its own approval inside the engine — unless its worker
        #    died (a time limit, a restart): then nobody listens any more, so it
        #    goes too, a minute past its deadline or once its run has ended.
        expired = (
            await db.execute(
                update(ApprovalRequest)
                .where(
                    ApprovalRequest.status == ApprovalStatus.PENDING,
                    or_(
                        and_(ApprovalRequest.run_id.in_(paused_run_ids), deadline < func.now()),
                        deadline + timedelta(seconds=_INLINE_APPROVAL_GRACE_SECONDS) < func.now(),
                        ApprovalRequest.run_id.in_(ended_run_ids),
                    ),
                )
                .values(status=ApprovalStatus.EXPIRED)
                .returning(ApprovalRequest.id)
            )
        ).scalars().all()
        await db.commit()
        if expired:
            logger.info("paused_approvals_expired count=%d", len(expired))

        # 1b. An approval step still unanswered at half its time: remind its
        #     owner, once. (A tool approval is short-lived; a step can wait a day.)
        try:
            await _remind_of_waiting_steps(db, redis_conn)
        except Exception:
            logger.warning("approval_reminders_failed", exc_info=True)

        # 2. Paused runs with no pending approval left → resume.
        pending_exists = (
            select(ApprovalRequest.id)
            .where(
                ApprovalRequest.run_id == Run.id,
                ApprovalRequest.status == ApprovalStatus.PENDING,
            )
            .exists()
        )
        ready = (
            await db.execute(
                select(Run.id)
                .where(Run.status == RunStatus.WAITING_APPROVAL, ~pending_exists)
                .limit(200)
            )
        ).scalars().all()

    for run_id in ready:
        await asyncio.to_thread(resume_agent_run_task.delay, run_id)
    if ready:
        logger.info("paused_runs_resume_enqueued count=%d", len(ready))


async def _remind_of_waiting_steps(db: AsyncSession, redis_conn: aioredis.Redis) -> int:
    """One "still waiting" notification per approval step whose request is past
    half its time. Claimed with an UPDATE, so two sweeps can't both send it."""
    from app.workers.pipeline_runner import APPROVAL_TOOL
    due = (await db.execute(
        update(ApprovalRequest)
        .where(
            ApprovalRequest.status == ApprovalStatus.PENDING,
            ApprovalRequest.tool_name == APPROVAL_TOOL,
            ApprovalRequest.reminded_at.is_(None),
            ApprovalRequest.timeout_seconds >= 1200,  # a short wait needs no reminder
            ApprovalRequest.created_at
            + func.make_interval(0, 0, 0, 0, 0, 0, ApprovalRequest.timeout_seconds / 2) < func.now(),
        )
        .values(reminded_at=func.now())
        .returning(ApprovalRequest.id, ApprovalRequest.user_id, ApprovalRequest.agent_id, ApprovalRequest.run_id,
                   ApprovalRequest.tool_input, ApprovalRequest.created_at, ApprovalRequest.timeout_seconds)
    )).all()
    for row in due:
        name = str((row.tool_input or {}).get("agent_name") or "your agent")
        left = max(1, int(row.timeout_seconds / 2 // 60))
        note = Notification(
            user_id=row.user_id, agent_id=row.agent_id, run_id=row.run_id, event="approval_needed",
            title=f"Still waiting for your approval: {name}"[:200],
            body=f"The run stops if nobody answers in about {left} minutes.",
        )
        db.add(note)
    await db.commit()  # the bell hears of them on commit (core/notify.py)
    if due:
        logger.info("approval_reminders_sent count=%d", len(due))
    return len(due)
