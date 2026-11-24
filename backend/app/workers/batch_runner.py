"""Run a batch: one agent over many tasks.

The items of a batch (`batch_run_items`) are the queue of record. Nothing
watches a batch while it runs:

- `advance` hands out as many pending items as may run now — each becomes an
  ordinary run, enqueued like any other — and closes the batch when nothing is
  left. It takes milliseconds and is safe to call at any time, from anywhere.
- `on_run_ended` is called when a run finishes: it records the item's outcome
  and asks for the next `advance`.
- `sweep` (every minute) repairs what a dead worker or a lost task left
  behind: an item whose run ended without the call above, a batch nobody is
  advancing.

An item's run has an id derived from (item, attempt), so handing an item out
twice can't make two runs. At most `concurrency` runs of a batch are in the
runs queue at a time — never the whole batch — and they count towards the
owner's plan limit of concurrent runs like any other run.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.metrics import batch_items_total, batch_sweep_repairs_total, batches_ended_total
from app.models.agent import Agent
from app.models.batch_run import BatchItemStatus, BatchRun, BatchRunItem, BatchRunStatus
from app.models.notification import Notification
from app.models.organization import Organization
from app.models.run import Run, RunStatus
from app.models.user import User
from app.workers import tasks

logger = logging.getLogger(__name__)

DEFAULT_CONCURRENCY = 3
# The runs worker serves every account from one pool of slots, so how many of
# them one batch may hold depends on the plan.
MAX_CONCURRENCY = {"pro": 5, "business": 10}
# Batches one account may have going at once.
MAX_ACTIVE_BATCHES = 2

# A run that failed for a reason the next item would fail for too: the batch
# stops (its remaining items stay pending) instead of burning through them.
_STOPPING_ERRORS = (
    ("INSUFFICIENT_CREDITS", "insufficient_credits"),
    ("AGENT_DELETED", "agent_unavailable"),
    ("USER_INACTIVE", "account_inactive"),
)
STOP_MESSAGES = {
    "insufficient_credits": "it ran out of credits",
    "agent_unavailable": "its agent is no longer available",
    "account_inactive": "the account is inactive",
}

_NAMESPACE = uuid.UUID("3d1c9a52-6b7e-4f0a-8c41-9e2f5a7b6c13")


def run_id_of(item_id: str, attempt: int) -> str:
    """The run of one attempt at one item — the same however often it is handed out."""
    return str(uuid.uuid5(_NAMESPACE, f"{item_id}:{attempt}"))


def max_concurrency(tier: str) -> int:
    return MAX_CONCURRENCY.get(tier, DEFAULT_CONCURRENCY)


def _session() -> Any:
    return tasks.infra._get_session_factory()()


def _enqueue_advance(batch_id: str) -> None:
    tasks.advance_batch_task.delay(batch_id)


async def _count(db: AsyncSession, batch_id: str, status: str) -> int:
    return (await db.execute(
        select(func.count()).select_from(BatchRunItem).where(
            BatchRunItem.batch_id == batch_id, BatchRunItem.status == status)
    )).scalar_one()


async def advance(batch_id: str) -> int:
    """Hand out the items that may run now; close the batch when none are
    left. Returns how many runs were enqueued."""
    to_enqueue: list[tuple[str, str]] = []  # (item id, run id)
    finished: tuple[str, str] | None = None  # (user id, notification id)

    async with _session() as db:
        # One advance per batch at a time: a second one waits here, then finds
        # the slots taken.
        batch = (await db.execute(
            select(BatchRun).where(BatchRun.id == batch_id).with_for_update()
        )).scalar_one_or_none()
        if batch is None:
            return 0
        running = await _count(db, batch_id, BatchItemStatus.RUNNING)

        if batch.status not in BatchRunStatus.ACTIVE:
            # Cancelled (or stopped) while runs were under way: closed once they are done.
            if batch.status == BatchRunStatus.CANCELLED and running == 0 and batch.completed_at is None:
                batch.completed_at = datetime.now(timezone.utc)
                await db.commit()
            return 0

        pending = await _count(db, batch_id, BatchItemStatus.PENDING)
        if pending == 0:
            if running == 0:
                finished = await _complete(db, batch)
            await db.commit()
        else:
            owner = (await db.execute(
                select(Agent.is_active, Agent.org_id, User.tier, User.is_active.label("user_active"))
                .select_from(BatchRun).join(Agent, Agent.id == BatchRun.agent_id)
                .join(User, User.id == BatchRun.user_id).where(BatchRun.id == batch_id)
            )).one_or_none()
            if owner is None or not owner.is_active or not owner.user_active:
                reason = "account_inactive" if owner is not None and not owner.user_active else "agent_unavailable"
                await _stop(db, batch, reason)
                await db.commit()
                return 0
            tier = owner.tier
            if owner.org_id:
                org_tier = (await db.execute(
                    select(Organization.tier).where(
                        Organization.id == owner.org_id, Organization.is_active.is_(True))
                )).scalar_one_or_none()
                tier = org_tier or tier

            # The same lock the API takes when it starts a run, so a run started
            # by hand and one handed out here can't both take the last slot.
            await db.execute(select(func.pg_advisory_xact_lock(func.hashtext(batch.user_id))))
            active = (await db.execute(
                select(func.count()).select_from(Run).where(
                    Run.user_id == batch.user_id, Run.status.in_(RunStatus.COUNTED))
            )).scalar_one()
            from app.core.llm_router import get_concurrent_limit
            slots = min(
                min(batch.concurrency, max_concurrency(tier)) - running,
                get_concurrent_limit(tier) - active,
            )
            if batch.status == BatchRunStatus.PENDING:
                batch.status = BatchRunStatus.RUNNING

            if slots > 0:
                items = (await db.execute(
                    select(BatchRunItem)
                    .where(BatchRunItem.batch_id == batch_id, BatchRunItem.status == BatchItemStatus.PENDING)
                    .order_by(BatchRunItem.position).limit(slots)
                    .with_for_update(skip_locked=True)
                )).scalars().all()
                for item in items:
                    run_id = run_id_of(item.id, item.attempt)
                    run_status = (await db.execute(
                        select(Run.status).where(Run.id == run_id))).scalar_one_or_none()
                    if run_status is None:
                        db.add(Run(id=run_id, agent_id=batch.agent_id, user_id=batch.user_id, task=item.task,
                                   status=RunStatus.PENDING, batch_id=batch.id))
                        await db.flush()  # the run first: the item refers to it
                        run_status = RunStatus.PENDING
                    item.run_id = run_id
                    item.status = BatchItemStatus.RUNNING
                    item.error = None
                    # (A run that is already further along was enqueued before;
                    # its end — or the sweep — records the item.)
                    if run_status == RunStatus.PENDING:
                        to_enqueue.append((item.id, run_id))
            await db.commit()

    if finished:
        await _announce(*finished)

    not_queued: list[str] = []
    for item_id, run_id in to_enqueue:
        try:
            await asyncio.to_thread(tasks.run_agent_task.delay, run_id)
        except Exception:
            logger.warning("batch_enqueue_failed batch=%s run=%s", batch_id, run_id, exc_info=True)
            not_queued.append(item_id)
    if not_queued:
        # The broker didn't take them: back to pending (their runs stay, and are
        # enqueued by the next advance).
        async with _session() as db:
            await db.execute(
                update(BatchRunItem)
                .where(BatchRunItem.id.in_(not_queued), BatchRunItem.status == BatchItemStatus.RUNNING)
                .values(status=BatchItemStatus.PENDING)
            )
            await db.commit()
    enqueued = len(to_enqueue) - len(not_queued)
    if enqueued:
        logger.info("batch_advanced batch=%s enqueued=%d", batch_id, enqueued)
    return enqueued


async def _complete(db: AsyncSession, batch: BatchRun) -> tuple[str, str]:
    batch.status = BatchRunStatus.COMPLETED
    batch.completed_at = datetime.now(timezone.utc)
    batches_ended_total.labels("completed").inc()
    agent_name = (await db.execute(select(Agent.name).where(Agent.id == batch.agent_id))).scalar_one_or_none()
    note = Notification(
        user_id=batch.user_id, agent_id=batch.agent_id, event="batch_complete",
        title=f"Your list is done: {agent_name or 'agent'}"[:200],
        body=(f"{batch.completed_count} of {batch.total_count} rows answered"
              + (f", {batch.failed_count} failed" if batch.failed_count else "") + " — download the table from Run on a list."),
    )
    db.add(note)
    logger.info("batch_done batch=%s completed=%d failed=%d", batch.id, batch.completed_count, batch.failed_count)
    return batch.user_id, note.id


async def _stop(db: AsyncSession, batch: BatchRun, reason: str) -> None:
    """Stop handing out items. What is running finishes; what is pending stays
    pending, for a resume."""
    batch.status = BatchRunStatus.STOPPED
    batch.stop_reason = reason
    batches_ended_total.labels("stopped").inc()
    agent_name = (await db.execute(select(Agent.name).where(Agent.id == batch.agent_id))).scalar_one_or_none()
    db.add(Notification(
        user_id=batch.user_id, agent_id=batch.agent_id, event="batch_stopped",
        title=f"Your list stopped: {agent_name or 'agent'}"[:200],
        body=f"It stopped because {STOP_MESSAGES.get(reason, reason)}. The remaining rows were not run — resume it from Run on a list.",
    ))
    logger.warning("batch_stopped batch=%s reason=%s", batch.id, reason)


async def _announce(user_id: str, notification_id: str) -> None:
    """Tell the owner's open pages (the bell) — best effort."""
    try:
        async with _session() as db:
            note = (await db.execute(
                select(Notification).where(Notification.id == notification_id))).scalar_one_or_none()
            if note is None:
                return
            redis_conn = await tasks.infra._get_redis()
            await tasks.infra._publish(redis_conn, f"user:{user_id}", "notification", {
                "id": note.id, "title": note.title, "body": note.body, "event": note.event,
                "run_id": None, "agent_id": note.agent_id, "is_read": False,
                "created_at": note.created_at.isoformat() if note.created_at else None,
            })
    except Exception:
        logger.debug("batch_announce_failed user=%s", user_id, exc_info=True)


def _stop_reason(error_message: str | None) -> str | None:
    for marker, reason in _STOPPING_ERRORS:
        if error_message and marker in error_message:
            return reason
    return None


def _blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, dict)):
        return not value
    return False


def nothing_found(result: str | None, output: Any) -> bool:
    """A finished row whose answer is empty: a structured answer with every
    field blank (the agent found none of it), or no text at all. Shown as
    "Nothing found", not as done — a row the agent couldn't use looks
    otherwise just like one it answered."""
    if isinstance(output, dict) and output:
        return all(_blank(v) for v in output.values())
    return not (result or "").strip()


async def on_run_ended(run_id: str) -> None:
    """Record the outcome of a batch item's run, once, and ask for the next
    item. A no-op for any other run, and for a run that hasn't ended."""
    async with _session() as db:
        run = (await db.execute(
            select(Run.status, Run.error_message, Run.batch_id, Run.result, Run.output).where(Run.id == run_id)
        )).one_or_none()
        if run is None or run.batch_id is None or run.status not in RunStatus.TERMINAL:
            return
        batch_id = run.batch_id
        succeeded = run.status == RunStatus.SUCCESS
        stopped = run.status == RunStatus.CANCELLED  # someone stopped this task's run
        empty = succeeded and nothing_found(run.result, run.output)
        if succeeded:
            item_status, error = BatchItemStatus.SUCCESS, None
        elif stopped:
            item_status, error = BatchItemStatus.CANCELLED, (run.error_message or "Stopped")[:500]
        else:
            item_status = BatchItemStatus.TIMEOUT if run.status == RunStatus.TIMEOUT else BatchItemStatus.ERROR
            error = (run.error_message or "Run did not complete")[:500]

        # Only a running item is recorded: a second call finds nothing to do.
        recorded = (await db.execute(
            update(BatchRunItem)
            .where(BatchRunItem.run_id == run_id, BatchRunItem.status == BatchItemStatus.RUNNING)
            .values(status=item_status, error=error, empty=empty)
            .returning(BatchRunItem.id)
        )).first()
        if recorded is None:
            await db.rollback()
            return
        batch_items_total.labels(item_status).inc()
        counter = BatchRun.completed_count if succeeded else BatchRun.cancelled_count if stopped else BatchRun.failed_count
        counts = {counter.key: counter + 1}
        if empty:
            counts["empty_count"] = BatchRun.empty_count + 1
        await db.execute(update(BatchRun).where(BatchRun.id == batch_id).values(counts))

        reason = None if succeeded or stopped else _stop_reason(run.error_message)
        if reason:
            batch = (await db.execute(
                select(BatchRun).where(BatchRun.id == batch_id).with_for_update())).scalar_one()
            if batch.status in BatchRunStatus.ACTIVE:
                await _stop(db, batch, reason)
        await db.commit()

    try:
        await asyncio.to_thread(_enqueue_advance, batch_id)
    except Exception:
        # The sweep advances it within a minute.
        logger.warning("batch_advance_enqueue_failed batch=%s", batch_id, exc_info=True)


async def sweep() -> int:
    """Repair what a dead worker or a lost task left behind. Returns how many
    items it recorded."""
    async with _session() as db:
        # Items whose run ended without telling the batch.
        ended = (await db.execute(
            select(BatchRunItem.run_id)
            .join(Run, Run.id == BatchRunItem.run_id)
            .where(BatchRunItem.status == BatchItemStatus.RUNNING, Run.status.in_(RunStatus.TERMINAL))
            .limit(500)
        )).scalars().all()
        # Items whose run is gone (deleted with its history).
        lost = (await db.execute(
            select(BatchRunItem.id, BatchRunItem.batch_id)
            .outerjoin(Run, Run.id == BatchRunItem.run_id)
            .where(BatchRunItem.status == BatchItemStatus.RUNNING, Run.id.is_(None))
            .limit(500)
        )).all()
        for item_id, batch_id in lost:
            gone = (await db.execute(
                update(BatchRunItem)
                .where(BatchRunItem.id == item_id, BatchRunItem.status == BatchItemStatus.RUNNING)
                .values(status=BatchItemStatus.ERROR, error="The run of this task no longer exists")
                .returning(BatchRunItem.id)
            )).first()
            if gone:
                await db.execute(update(BatchRun).where(BatchRun.id == batch_id)
                                 .values(failed_count=BatchRun.failed_count + 1))
        await db.commit()
        # Batches that may have items to hand out, or are waiting to be closed.
        open_batches = (await db.execute(
            select(BatchRun.id).where(
                BatchRun.status.in_(BatchRunStatus.ACTIVE)
                | ((BatchRun.status == BatchRunStatus.CANCELLED) & BatchRun.completed_at.is_(None))
            ).order_by(BatchRun.created_at).limit(200)
        )).scalars().all()

    for run_id in ended:
        await on_run_ended(run_id)
    for batch_id in open_batches:
        try:
            await advance(batch_id)
        except Exception:
            logger.warning("batch_sweep_advance_failed batch=%s", batch_id, exc_info=True)
    recorded = len(ended) + len(lost)
    if recorded:
        batch_sweep_repairs_total.inc(recorded)
        logger.warning("batch_sweep_recorded items=%d", recorded)
    return recorded
