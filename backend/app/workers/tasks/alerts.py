"""Evaluating the alert rules people set on their agents.
"""
import asyncio
import logging
from datetime import datetime, timezone

from app.utils.email import send_email
from app.workers.celery_app import celery_app
from app.workers.loop import run_async
from app.workers.tasks import infra

logger = logging.getLogger(__name__)


@celery_app.task(
    name="evaluate_alert_rules",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def evaluate_alert_rules_task() -> None:
    """Evaluate all active alert rules and fire notifications when thresholds are crossed."""
    run_async(_evaluate_alert_rules())


async def _evaluate_alert_rules() -> None:
    """Check the rules (core/alerts.py): incidents begin, remind and end; the
    alerts they make go out in the app and, after the commit, by email."""
    from app.core import alerts

    redis_conn = await infra._get_redis()
    lock_key = "lock:evaluate_alert_rules"
    if not await redis_conn.set(lock_key, "1", nx=True, ex=300):
        logger.debug("Skipping evaluate_alert_rules — another instance holds the lock")
        return

    try:
        async with infra._get_session_factory()() as db:
            try:
                checked = await alerts.check_all(db, datetime.now(timezone.utc))
                await db.commit()
            except Exception:
                logger.exception("Failed to evaluate alert rules")
                return
        if checked.emails:
            results = await asyncio.gather(*(send_email(n.to, n.subject, n.html) for n in checked.emails),
                                           return_exceptions=True)
            for n, exc in zip(checked.emails, results):
                if isinstance(exc, Exception):
                    logger.warning("Failed to send alert email to=%s", n.to, exc_info=exc)
        if checked.fired or checked.resolved or checked.reminded:
            logger.info("alert_evaluation_complete started=%d reminded=%d resolved=%d",
                        checked.fired, checked.reminded, checked.resolved)
    finally:
        # Release lock so next beat invocation can run at the intended 120s interval
        await redis_conn.delete(lock_key)
