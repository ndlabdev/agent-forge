"""Outgoing webhooks: the callback after a run, delivering and re-trying deliveries.
"""
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.run import Run
from app.workers.celery_app import celery_app
from app.workers.loop import run_async

logger = logging.getLogger(__name__)


async def _send_webhook_callback(
    db: AsyncSession, run: Run, agent: Agent, chat_message_id: str | None = None
) -> None:
    """Queue the run's callback, if a webhook wants it (core/webhooks.py) —
    sent by deliver_webhook, never from the worker that ran the agent."""
    try:
        from app.core import webhooks
        delivery_id = await webhooks.queue_for_run(db, run, chat_message_id)
        if delivery_id:
            await db.commit()
            await webhooks.enqueue(delivery_id)
    except Exception:
        logger.exception("webhook_queue_failed run=%s agent=%s", run.id, agent.id)


@celery_app.task(
    name="deliver_webhook",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    soft_time_limit=60,
    time_limit=90,
)
def deliver_webhook_task(delivery_id: str) -> None:
    """One attempt at a webhook delivery (its retries are scheduled by it)."""
    from app.core import webhooks
    run_async(webhooks.deliver(delivery_id))


@celery_app.task(
    name="sweep_webhook_deliveries",
    soft_time_limit=60,
    time_limit=90,
)
def sweep_webhook_deliveries_task() -> None:
    from app.core import webhooks
    run_async(webhooks.sweep())
