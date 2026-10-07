"""Send a finished run's trace to the platform collector (env) and to the
run owner's own destinations (Settings → Observability)."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core import tracing

logger = logging.getLogger(__name__)


async def deliver(db: AsyncSession, dest: Any, run: Any, agent: Any, *, provider: str | None,
                  conversation_id: str | None = None) -> tuple[bool, str]:
    """Send to one user destination; records its last status. Never raises."""
    from app.utils.crypto import decrypt_api_key_async

    try:
        headers = json.loads(await decrypt_api_key_async(dest.headers_encrypted)) if dest.headers_encrypted else {}
        body = tracing.encode(run, agent, include_content=dest.include_content, provider=provider,
                              conversation_id=conversation_id)
        code = await tracing.send(tracing.traces_url(dest.endpoint), headers, body)
        ok = 200 <= code < 300
        message = "Trace accepted" if ok else f"The endpoint answered HTTP {code}"
    except tracing.SendError as exc:
        ok, message = False, str(exc)
    except Exception as exc:
        logger.warning("trace_export_failed dest=%s err=%s", dest.id, type(exc).__name__)
        ok, message = False, "Couldn't send the trace"
    dest.last_status = "ok" if ok else "error"
    dest.last_error = None if ok else message[:300]
    dest.last_export_at = datetime.now(timezone.utc)
    return ok, message


async def export_run(db: AsyncSession, run_id: str) -> int:
    """Export one run (any terminal status). Returns how many sends succeeded."""
    from app.core import llm_router
    from app.models.agent import Agent
    from app.models.chat import ChatMessage
    from app.models.run import Run
    from app.models.trace_export import TraceExport

    row = (await db.execute(
        select(Run, Agent).outerjoin(Agent, Run.agent_id == Agent.id).where(Run.id == run_id)
    )).one_or_none()
    if row is None:
        return 0
    run, agent = row
    try:
        provider = llm_router.get_provider(run.model_used) if run.model_used else None
    except Exception:
        provider = None
    conversation_id = (await db.execute(
        select(ChatMessage.session_id).where(ChatMessage.run_id == run.id).limit(1)
    )).scalar_one_or_none()

    sent = 0
    settings = get_settings()
    if settings.OTEL_EXPORTER_OTLP_ENDPOINT:
        try:
            body = tracing.encode(run, agent, include_content=settings.OTEL_TRACE_CONTENT,
                                  service_name=settings.OTEL_SERVICE_NAME, provider=provider,
                                  conversation_id=conversation_id)
            code = await tracing.send(tracing.traces_url(settings.OTEL_EXPORTER_OTLP_ENDPOINT),
                                      tracing.parse_env_headers(settings.OTEL_EXPORTER_OTLP_HEADERS), body,
                                      trusted=True)
            sent += 200 <= code < 300
            if not 200 <= code < 300:
                logger.warning("platform_trace_rejected run=%s status=%d", run.id, code)
        except Exception as exc:
            logger.warning("platform_trace_failed run=%s err=%s", run.id, type(exc).__name__)

    dests = (await db.execute(
        select(TraceExport).where(TraceExport.user_id == run.user_id, TraceExport.enabled.is_(True))
    )).scalars().all()
    for dest in dests:
        ok, _ = await deliver(db, dest, run, agent, provider=provider, conversation_id=conversation_id)
        sent += ok
    if dests:
        await db.commit()
    return sent


async def user_has_destinations(db: AsyncSession, user_id: str) -> bool:
    from app.models.trace_export import TraceExport
    return (await db.execute(
        select(TraceExport.id).where(TraceExport.user_id == user_id, TraceExport.enabled.is_(True)).limit(1)
    )).scalar_one_or_none() is not None
