"""Send a finished run's trace — and a finished workflow run's root span — to
the platform collector (env) and to the owner's own destinations
(Settings → Observability)."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core import tracing

logger = logging.getLogger(__name__)


async def _post(dest: Any, make_body: Callable[[bool], bytes]) -> tuple[bool, str]:
    """Send to one user destination; records its last status. Never raises."""
    from app.utils.crypto import decrypt_api_key_async

    try:
        headers = json.loads(await decrypt_api_key_async(dest.headers_encrypted)) if dest.headers_encrypted else {}
        code = await tracing.send(tracing.traces_url(dest.endpoint), headers, make_body(dest.include_content))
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


async def deliver(db: AsyncSession, dest: Any, run: Any, agent: Any, *, provider: str | None,
                  conversation_id: str | None = None, workflow_run_id: str | None = None) -> tuple[bool, str]:
    """Send one run's trace to one user destination."""
    return await _post(dest, lambda include_content: tracing.encode(
        run, agent, include_content=include_content, provider=provider, conversation_id=conversation_id,
        workflow_run_id=workflow_run_id))


async def _send_everywhere(db: AsyncSession, user_id: str, label: str, make_body: Callable[[bool], bytes]) -> int:
    """To the platform collector (env) and the owner's destinations. Returns how many sends succeeded."""
    from app.models.trace_export import TraceExport

    sent = 0
    settings = get_settings()
    if settings.OTEL_EXPORTER_OTLP_ENDPOINT:
        try:
            code = await tracing.send(tracing.traces_url(settings.OTEL_EXPORTER_OTLP_ENDPOINT),
                                      tracing.parse_env_headers(settings.OTEL_EXPORTER_OTLP_HEADERS),
                                      make_body(settings.OTEL_TRACE_CONTENT), trusted=True)
            sent += 200 <= code < 300
            if not 200 <= code < 300:
                logger.warning("platform_trace_rejected %s status=%d", label, code)
        except Exception as exc:
            logger.warning("platform_trace_failed %s err=%s", label, type(exc).__name__)

    dests = (await db.execute(
        select(TraceExport).where(TraceExport.user_id == user_id, TraceExport.enabled.is_(True))
    )).scalars().all()
    for dest in dests:
        ok, _ = await _post(dest, make_body)
        sent += ok
    if dests:
        await db.commit()
    return sent


async def export_run(db: AsyncSession, run_id: str) -> int:
    """Export one run (any terminal status). Returns how many sends succeeded."""
    from app.core import llm_router
    from app.models.agent import Agent
    from app.models.chat import ChatMessage
    from app.models.run import Run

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
    # A workflow step — or a run delegated to from one — belongs to the workflow's trace.
    workflow_run_id = run.workflow_run_id
    if not workflow_run_id and run.root_run_id:
        workflow_run_id = (await db.execute(
            select(Run.workflow_run_id).where(Run.id == run.root_run_id)
        )).scalar_one_or_none()

    return await _send_everywhere(
        db, run.user_id, f"run={run.id}",
        lambda include_content: tracing.encode(
            run, agent, include_content=include_content, service_name=get_settings().OTEL_SERVICE_NAME,
            provider=provider, conversation_id=conversation_id, workflow_run_id=workflow_run_id),
    )


async def export_workflow_run(db: AsyncSession, workflow_run_id: str) -> int:
    """Export the root span of a finished workflow run — the parent of its
    steps' runs, which were exported as each finished."""
    from app.models.workflow import Workflow
    from app.models.workflow_run import WorkflowRun

    row = (await db.execute(
        select(WorkflowRun, Workflow.name).outerjoin(Workflow, WorkflowRun.workflow_id == Workflow.id)
        .where(WorkflowRun.id == workflow_run_id)
    )).one_or_none()
    if row is None:
        return 0
    wf_run, name = row
    return await _send_everywhere(
        db, wf_run.user_id, f"workflow_run={wf_run.id}",
        lambda include_content: tracing.encode_workflow(
            wf_run, name, include_content=include_content, service_name=get_settings().OTEL_SERVICE_NAME),
    )


async def user_has_destinations(db: AsyncSession, user_id: str) -> bool:
    from app.models.trace_export import TraceExport
    return (await db.execute(
        select(TraceExport.id).where(TraceExport.user_id == user_id, TraceExport.enabled.is_(True)).limit(1)
    )).scalar_one_or_none() is not None
