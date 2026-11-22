"""A chat message: the run_chat_message task that answers it.
"""
import logging
from types import SimpleNamespace

from sqlalchemy import select

from app.core import run_timing
from app.workers.celery_app import celery_app
from app.workers.loop import run_async
from app.workers.tasks import infra
from app.workers.tasks.agent_run import _execute
from app.workers.tasks.chat_history import _build_chat_history

logger = logging.getLogger(__name__)


@celery_app.task(
    name="run_chat_message",
    bind=True,
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    # Same headroom as run_agent: a chat turn can be a Deep Research run
    # (up to RESEARCH_MAX_SECONDS) — the global 600s limit would kill it.
    soft_time_limit=3300,
    time_limit=3540,
)
def run_chat_message_task(self, message_id: str) -> None:
    """Execute the assistant turn for a ChatMessage placeholder.

    Reads the linked Run + prior chat history, calls the engine with history,
    and back-fills the ChatMessage on completion (handled by _execute_inner).
    """
    from app.core.engine import truncate_chat_history
    from app.core.metrics import task_duration_seconds

    async def _run() -> None:
        from app.models.chat import ChatMessage

        async with infra._get_session_factory()() as db:
            msg_result = await db.execute(
                select(ChatMessage).where(ChatMessage.id == message_id)
            )
            msg = msg_result.scalar_one_or_none()
            if not msg or not msg.run_id:
                logger.warning("chat_message_missing_or_no_run message=%s", message_id)
                return
            # The placeholder is created with the run: TTFT counts from there.
            run_timing.start(SimpleNamespace(id=msg.run_id, created_at=msg.created_at))
            # `msg` is the assistant placeholder at sequence N+1; the user
            # message we're answering is at N. Exclude both — the user turn
            # is delivered through run.task / run.attachments by the engine.
            with run_timing.phase("chat_history"):
                history_raw = await _build_chat_history(db, msg.session_id, msg.sequence - 1)

        history = truncate_chat_history(history_raw)
        await _execute(msg.run_id, history=history, chat_message_id=message_id, allow_suspend=True)

    with task_duration_seconds.labels("run_chat_message").time():
        run_async(_run())
