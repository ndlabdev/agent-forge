import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from secrets import token_hex

from collections.abc import Callable
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, WebSocket, WebSocketDisconnect, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select, and_, or_, update, exists as sa_exists
from sqlalchemy.orm import defer

from app.api.deps import get_current_user, get_owned_agent, get_single_step_agent, require_scope
from app.core.run_access import own_runs, visible_runs
from app.core.agent_access import Access
from app.core.rate_limit import check_rate_limit, run_rate_limit, run_rating_rate_limit
from app.core import memory
from app.core.database import AsyncSessionFactory, get_db
from app.core.collaboration import COLLAB_TREE_BUDGET_SECONDS, FAN_IN_RESERVE_SECONDS
from app.core.engine import (
    TIMEOUT_SECONDS,
    AUDIO_CONTENT_TYPES,
    IMAGE_CONTENT_TYPES,
    get_audio_limits,
    get_image_limits,
)
from app.config import get_settings
from app.core.logging_config import request_id_var
from app.core.metrics import ws_active_connections
from app.core.redis_client import get_pubsub_redis, is_token_blacklisted, is_user_tokens_revoked
from app.models.agent import Agent
from app.models.run import Run, RunStatus
from app.models.user import User
from app.models.user_api_key import UserApiKey
from app.schemas.responses import RunListResponse, RunResponse
from app.schemas.run import ResearchOptions, ResearchPlanRequest, RunCreate, RunListOut, RunOut, RunRatingUpdate
from app.utils.pagination import encode_cursor, decode_cursor
from app.utils.security import decode_token
from app.utils.storage import save_upload
from app.workers.tasks import run_agent_task

logger = logging.getLogger(__name__)

agents_router = APIRouter()
runs_router = APIRouter()

_VALID_RUN_STATUSES = RunStatus.ALL
_DONE_STATUSES = RunStatus.TERMINAL


def _status_is(run_status: str):
    """A status filter; "failed" is an error or a time-out (as Analytics counts it)."""
    if run_status == "failed":
        return Run.status.in_((RunStatus.ERROR, RunStatus.TIMEOUT))
    return Run.status == run_status


def _moment(value: str, end: bool = False) -> datetime:
    """A date filter's moment, in UTC: a day (YYYY-MM-DD) starts at 00:00 UTC
    (with *end*: the next day's start); a time without a zone is UTC."""
    from datetime import timedelta, timezone
    if len(value) == 10:
        d = datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
        return d + timedelta(days=1) if end else d
    t = datetime.fromisoformat(value)
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)

# Where a run came from (docs/RUNS_UI_PLAN.md §3.1), first match wins.
RUN_SOURCES = ("manual", "chat", "schedule", "batch", "step", "widget", "webhook", "api", "eval")


def _source_of_run():
    """SQL for a run's source. "step": made by another run (a step of a
    multi-step agent's run, or a delegation); "chat": a turn of a
    conversation; "manual": started here (Run, New run, Run again)."""
    from sqlalchemy import case

    from app.models.chat import ChatMessage
    in_chat = sa_exists().where(ChatMessage.run_id == Run.id)
    return case(
        (Run.origin == "eval", "eval"),
        (Run.parent_run_id.is_not(None), "step"),
        (Run.origin == "widget", "widget"),
        (Run.origin == "webhook", "webhook"),
        (Run.origin.in_(("mcp", "a2a")), "api"),
        (Run.schedule_id.is_not(None), "schedule"),
        (Run.batch_id.is_not(None), "batch"),
        (in_chat, "chat"),
        else_="manual",
    )


async def _waited_for_approval_ms(db: AsyncSession, run_id: str) -> int:
    """How long the run sat waiting for a person to approve its tool calls —
    part of its duration, not time it worked (docs/RUNS_UI_PLAN.md §3.2). A
    request not decided yet counts until now, at most its timeout."""
    from datetime import timedelta, timezone

    from app.models.approval_request import ApprovalRequest
    rows = (await db.execute(
        select(ApprovalRequest.created_at, ApprovalRequest.decided_at, ApprovalRequest.timeout_seconds)
        .where(ApprovalRequest.run_id == run_id).limit(200))).all()
    now = datetime.now(timezone.utc)
    total = 0.0
    for created, decided, timeout in rows:
        if created is None:
            continue
        created = created if created.tzinfo else created.replace(tzinfo=timezone.utc)
        end = decided or min(now, created + timedelta(seconds=timeout or 0))
        end = end if end.tzinfo else end.replace(tzinfo=timezone.utc)
        total += max((end - created).total_seconds(), 0)
    return int(total * 1000)


_NOT_ON_ITS_OWN = {
    "step": "This run was made by another run — run that one again instead",
    "chat": "This was a turn of a conversation — continue it in the chat",
    "eval": "This was a case of an eval — run the eval again",
    "widget": "This was a website visitor's question",
}


def _session_of_run():
    """The conversation a chat turn belongs to (idx_chat_messages_run)."""
    from app.models.chat import ChatMessage
    return select(ChatMessage.session_id).where(ChatMessage.run_id == Run.id).limit(1).scalar_subquery()


async def _names_of_others(db: AsyncSession, user_ids: set[str], me: str) -> dict[str, str]:
    """{user id: name} for the runs of others among *user_ids* — by name, never
    by email address (docs/ORG_PLAN.md §11.6)."""
    others = user_ids - {me}
    if not others:
        return {}
    rows = (await db.execute(select(User.id, User.name).where(User.id.in_(others)))).all()
    return {uid: name or "a member" for uid, name in rows}


def _run_response(run: Run, agent_name: str | None = None) -> dict:
    data = RunOut.model_validate(run).model_dump()
    data["agent_name"] = agent_name
    return {"status": "success", "data": data}


def _check_research_depth(depth: str, tier: str) -> None:
    from app.core import research as deep_research
    allowed = deep_research.allowed_depths(tier)
    if depth not in allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "RESEARCH_DEPTH_NOT_ALLOWED",
                "message": (
                    f"'{depth}' research isn't available on the {tier} plan"
                    + (f" (available: {', '.join(allowed)})." if allowed else ".")
                ),
                "allowed": allowed,
            },
        )


async def _prewarm_query_embedding(db: AsyncSession, agent, task: str, mode: str) -> None:
    if mode == "research" or not task:
        return
    # Guardrails "hide from the model": the engine embeds the labelled text;
    # the raw message must not be sent to the embedding provider.
    pii = ((agent.guardrails or {}).get("pii") or {}).get("input")
    if pii in ("hide", "block"):
        return
    try:
        from app.core import query_embedding
        if await query_embedding.has_recall_sources(db, agent.id, notes=memory.notes_on(agent)):
            query_embedding.prewarm(task)
    except Exception:
        logger.debug("query_embedding_prewarm_skipped agent=%s", agent.id, exc_info=True)


async def _preflight_and_create_run(
    agent_id: str,
    task: str,
    current_user: User,
    db: AsyncSession,
    attachments: list[dict] | None = None,
    run_id: str | None = None,
    debug: bool = False,
    auto_dispatch: bool = True,
    mode: str = "standard",
    research: dict | None = None,
    origin: str | None = None,
    signed_in: bool = False,
    schedule_id: str | None = None,
    agent: Agent | None = None,
) -> Run:
    """Shared run creation logic: validates credits, concurrency, creates Run row.

    *signed_in*: the caller is the person themselves, signed in to the web app
    (not an API key, a webhook, a widget visitor, a schedule…). Only then does
    the run know who it talks to, for memory about that person.

    If *auto_dispatch* is True (default), enqueues `run_agent_task` after commit.
    Callers handling their own dispatch (e.g. chat → `run_chat_message_task`)
    must pass False to avoid the engine being run twice.
    """
    # *agent*: already checked by the caller (a webhook trigger: core/agent_access).
    if agent is None:
        agent = await get_owned_agent(agent_id, current_user.id, db, need=Access.USE)
    if agent.pipeline:
        # Its input is the task text: steps get it as {{input}}.
        if mode == "research" or attachments:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "NOT_FOR_MULTI_STEP_AGENT",
                        "message": "An agent with steps takes a text task only (no files, no Deep Research mode)"},
            )
    # Start embedding the question now (core/query_embedding.py): it runs
    # while the run is saved, dispatched, queued and loaded, instead of after.
    await _prewarm_query_embedding(db, agent, task, mode)

    from app.core.llm_router import select_model, get_credit_cost, get_concurrent_limit, get_provider, get_models
    from app.models.organization import Organization

    db_models = await get_models(db)

    org = None
    if agent.org_id:
        org_result = await db.execute(
            select(Organization).where(and_(Organization.id == agent.org_id, Organization.is_active == True))  # noqa: E712
        )
        org = org_result.scalar_one_or_none()

    effective_tier = org.tier if org else current_user.tier
    model = select_model(effective_tier, agent.model_preference, task, db_models=db_models)
    credit_cost = get_credit_cost(model, db_models=db_models)
    if agent.pipeline:
        # The run itself costs nothing; each step's run reserves its own
        # credits when it starts. Ask up front for at least one of the
        # cheapest per agent step, so a run doesn't begin already doomed.
        cheapest = min((m.credit_cost for m in db_models.values()), default=1)
        credit_cost = cheapest * sum(
            1 if step.get("step_type", "agent") == "agent" else len(step.get("branches") or [])
            for step in agent.pipeline
        )
    if mode == "research":
        from app.core import research as deep_research
        from app.core.research import planner
        depth = (research or {}).get("depth", "quick")
        _check_research_depth(depth, effective_tier)
        if (research or {}).get("plan"):
            try:
                research["plan"] = planner.validate_plan(research["plan"], deep_research.profile(depth))
            except planner.PlanError as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail={"code": "RESEARCH_PLAN_INVALID", "message": str(exc)},
                )
        credit_cost = deep_research.credit_cost(credit_cost, depth)

    byok_result = await db.execute(
        select(UserApiKey.id).where(
            UserApiKey.user_id == current_user.id,
            UserApiKey.provider == get_provider(model),
            UserApiKey.is_active == True,  # noqa: E712
        ).limit(1)
    )
    has_byok = byok_result.scalar_one_or_none() is not None

    if not has_byok:
        available_credits = org.credits if org else current_user.credits
        if available_credits < credit_cost:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail={"code": "INSUFFICIENT_CREDITS", "message": f"Need {credit_cost} credits for this run ({model})"},
            )

    concurrent_limit = get_concurrent_limit(effective_tier)

    # Advisory lock on user ID prevents TOCTOU race where two concurrent
    # requests both pass the count check and both create runs.
    user_lock_key = func.hashtext(current_user.id)
    await db.execute(select(func.pg_advisory_xact_lock(user_lock_key)))

    active_count_result = await db.execute(
        select(func.count()).select_from(Run).where(
            and_(Run.user_id == current_user.id, Run.status.in_(RunStatus.COUNTED))
        )
    )
    active_count = active_count_result.scalar() or 0
    if active_count >= concurrent_limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "CONCURRENT_LIMIT_EXCEEDED",
                "message": f"Maximum {concurrent_limit} concurrent runs allowed on {effective_tier} plan",
            },
        )

    run_kwargs: dict = dict(
        agent_id=agent_id,
        user_id=current_user.id,
        task=task,
        status=RunStatus.PENDING,
        attachments=attachments,
        debug_mode=debug,
        mode=mode,
        research=research if mode == "research" else None,
        origin=origin,
        schedule_id=schedule_id,
        # Who the run talks to, for memory about them: only a signed-in person,
        # only an ordinary run (not Deep Research, not from MCP / A2A).
        memory_subject=(memory.subject_of_signed_in(agent.id, current_user.id)
                        if signed_in and mode == "standard" and origin is None and not agent.pipeline else None),
    )
    if run_id:
        run_kwargs["id"] = run_id
    run = Run(**run_kwargs)
    db.add(run)
    await db.commit()
    await db.refresh(run)

    if auto_dispatch:
        await asyncio.to_thread(run_agent_task.delay, run.id)  # blocking broker I/O
    return run


# POST /agents/{id}/run?wait= (docs/DEVELOPERS_PLAN.md G3).
RUN_WAIT_MAX_SECONDS = 120
_RUN_WAIT_POLL_SECONDS = 1.0


@agents_router.post("/{agent_id}/run", status_code=status.HTTP_201_CREATED, summary="Start a new agent run", response_model=RunResponse)
async def create_run(
    agent_id: str,
    body: RunCreate,
    request: Request,
    response: Response,
    wait: int = Query(0, ge=0, le=RUN_WAIT_MAX_SECONDS, description=(
        "Wait up to this many seconds for the run to end and answer with it: 200 when it ended, "
        "202 when it is still working (or waits for an approval). 0: answer at once, 201")),
    current_user: User = Depends(require_scope("runs:create")),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(run_rate_limit),
) -> dict:
    research = None
    if body.mode == "research":
        research = (body.research or ResearchOptions()).model_dump()
    run = await _preflight_and_create_run(
        agent_id, body.task, current_user, db, debug=body.debug, mode=body.mode, research=research,
        signed_in=memory.signed_in(request),
    )
    if not wait:
        return _run_response(run)
    run = await _wait_for_end(db, run.id, wait)
    response.status_code = status.HTTP_200_OK if run.status in RunStatus.TERMINAL else status.HTTP_202_ACCEPTED
    return _run_response(run)


async def _wait_for_end(db: AsyncSession, run_id: str, seconds: int) -> Run:
    """The run once it has ended — or as it is after *seconds*, or once it
    waits for a person (nothing will change until someone decides)."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + seconds
    while True:
        # Read afresh each time; the connection goes back to the pool between looks.
        run = (await db.execute(select(Run).where(Run.id == run_id)
                                .execution_options(populate_existing=True))).scalar_one()
        await db.commit()
        if run.status in RunStatus.TERMINAL or run.status == RunStatus.WAITING_APPROVAL or loop.time() >= deadline:
            return run
        await asyncio.sleep(_RUN_WAIT_POLL_SECONDS)


@agents_router.post("/{agent_id}/research/plan", summary="Draft a Deep Research plan to review before running")
async def plan_research(
    agent_id: str,
    body: ResearchPlanRequest,
    current_user: User = Depends(require_scope("runs:create")),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(run_rate_limit),
) -> dict:
    """One planning call with the agent's model — no run, no credits held.
    Returns the plan, the planner's clarifying questions (each with the
    assumption the plan makes) and the credits the run will reserve. Send
    the (edited) plan back as research.plan to run it without re-planning."""
    from app.core import research as deep_research
    from app.core.llm_router import get_credit_cost, get_models, get_provider, select_model
    from app.core.metrics import research_plans_total
    from app.core.research import llm as research_llm, planner
    from app.models.organization import Organization
    from app.utils.crypto import decrypt_api_key_async

    agent = await get_single_step_agent(agent_id, current_user.id, db, need=Access.USE)
    org = None
    if agent.org_id:
        org = (
            await db.execute(
                select(Organization).where(and_(Organization.id == agent.org_id, Organization.is_active == True))  # noqa: E712
            )
        ).scalar_one_or_none()
    tier = org.tier if org else current_user.tier
    _check_research_depth(body.depth, tier)

    db_models = await get_models(db)
    model = select_model(tier, agent.model_preference, body.task, db_models=db_models)
    key_row = (
        await db.execute(
            select(UserApiKey.encrypted_key).where(
                UserApiKey.user_id == current_user.id,
                UserApiKey.provider == get_provider(model),
                UserApiKey.is_active == True,  # noqa: E712
            ).limit(1)
        )
    ).scalar_one_or_none()
    api_key = None
    if key_row:
        try:
            api_key = await decrypt_api_key_async(key_row)
        except Exception:
            api_key = None

    depth = deep_research.profile(body.depth)
    llm = research_llm.build(model, api_key)
    try:
        plan = await planner.make_plan(
            llm, body.task, depth, answers=planner.clean_answers([a.model_dump() for a in body.answers]),
        )
    except Exception as exc:
        research_plans_total.labels(outcome="error").inc()
        logger.warning("research_plan_failed agent=%s err=%s", agent_id, type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "RESEARCH_PLAN_FAILED",
                    "message": "Couldn't draft a plan right now — try again, or start the research directly."},
        )
    research_plans_total.labels(outcome="ok").inc()
    return {
        "status": "success",
        "data": {
            "plan": plan,
            "depth": body.depth,
            "limits": {
                "max_subquestions": depth.max_subquestions,
                "queries_per_subquestion": depth.queries_per_subquestion,
            },
            "credits": None if key_row else deep_research.credit_cost(get_credit_cost(model, db_models=db_models), body.depth),
            "model": model,
        },
    }


@agents_router.post("/{agent_id}/run/upload", status_code=status.HTTP_201_CREATED, summary="Start a run with file attachments", response_model=RunResponse)
async def create_run_with_files(
    request: Request,
    agent_id: str,
    task: str = Form(..., min_length=1, max_length=10000),
    debug: bool = Form(False),
    files: list[UploadFile] = File(...),
    current_user: User = Depends(require_scope("runs:create")),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(run_rate_limit),
) -> dict:
    task = task.strip()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_TASK", "message": "Task cannot be empty or whitespace only"},
        )

    if not files:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "NO_FILES", "message": "At least one file is required"},
        )

    settings = get_settings()
    if len(files) > settings.UPLOAD_MAX_FILES_PER_RUN:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "TOO_MANY_FILES", "message": f"Maximum {settings.UPLOAD_MAX_FILES_PER_RUN} files per run"},
        )

    # Tier-based multi-modal limits (image + audio count / per-file size)
    image_limits = get_image_limits(current_user.tier)
    max_images = image_limits["max_images"]
    max_image_size_bytes = image_limits["max_image_size_mb"] * 1024 * 1024
    audio_limits = get_audio_limits(current_user.tier)
    max_audio = audio_limits["max_audio"]
    max_audio_size_bytes = audio_limits["max_audio_size_mb"] * 1024 * 1024

    # Pre-flight count checks (cheap, before any I/O)
    image_files_count = sum(1 for f in files if (f.content_type or "") in IMAGE_CONTENT_TYPES)
    if image_files_count > max_images:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "IMAGE_LIMIT_EXCEEDED",
                "message": (
                    f"Your '{current_user.tier}' plan allows {max_images} image(s) per run. "
                    f"Upgrade to send more."
                ),
                "tier": current_user.tier,
                "max_images": max_images,
            },
        )
    audio_files_count = sum(1 for f in files if (f.content_type or "") in AUDIO_CONTENT_TYPES)
    if audio_files_count > max_audio:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "AUDIO_LIMIT_EXCEEDED",
                "message": (
                    f"Your '{current_user.tier}' plan allows {max_audio} audio file(s) per run. "
                    f"Upgrade to send audio." if max_audio == 0 else
                    f"Your '{current_user.tier}' plan allows {max_audio} audio file(s) per run."
                ),
                "tier": current_user.tier,
                "max_audio": max_audio,
            },
        )

    # Pre-generate run ID so files are stored under the actual run directory
    run_id = str(uuid.uuid4())

    attachment_list = []
    try:
        for file in files:
            # Audio may legitimately exceed the default per-file cap, so raise the
            # storage ceiling for audio; the tier size is enforced below.
            is_audio = (file.content_type or "") in AUDIO_CONTENT_TYPES
            is_image = (file.content_type or "") in IMAGE_CONTENT_TYPES
            # Cap the stream at the per-tier limit so a paid tier's larger image
            # cap (e.g. business 20MB) isn't clipped by the 10MB global default.
            att = await save_upload(
                current_user.id, run_id, file,
                max_bytes=max_audio_size_bytes if is_audio else max_image_size_bytes if is_image else None,
            )
            att_type = att.get("content_type", "")
            att_size = att.get("size", 0)
            # Enforce per-image size against persisted bytes (covers f.size=None bypass)
            if att_type in IMAGE_CONTENT_TYPES and att_size > max_image_size_bytes:
                from app.utils.storage import delete_run_files
                await asyncio.to_thread(delete_run_files, current_user.id, run_id)
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail={
                        "code": "IMAGE_SIZE_EXCEEDED",
                        "message": (
                            f"Image '{att.get('filename')}' exceeds the {image_limits['max_image_size_mb']}MB "
                            f"limit for the '{current_user.tier}' plan."
                        ),
                        "tier": current_user.tier,
                        "max_image_size_mb": image_limits["max_image_size_mb"],
                    },
                )
            if att_type in AUDIO_CONTENT_TYPES and att_size > max_audio_size_bytes:
                from app.utils.storage import delete_run_files
                await asyncio.to_thread(delete_run_files, current_user.id, run_id)
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail={
                        "code": "AUDIO_SIZE_EXCEEDED",
                        "message": (
                            f"Audio '{att.get('filename')}' exceeds the {audio_limits['max_audio_size_mb']}MB "
                            f"limit for the '{current_user.tier}' plan."
                        ),
                        "tier": current_user.tier,
                        "max_audio_size_mb": audio_limits["max_audio_size_mb"],
                    },
                )
            attachment_list.append(att)
    except ValueError as exc:
        from app.utils.storage import delete_run_files
        await asyncio.to_thread(delete_run_files, current_user.id, run_id)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "UPLOAD_ERROR", "message": str(exc)},
        )

    try:
        run = await _preflight_and_create_run(
            agent_id, task, current_user, db,
            attachments=attachment_list, run_id=run_id, debug=debug, signed_in=memory.signed_in(request),
        )
    except Exception:
        # Clean up orphaned files if run creation fails (e.g. insufficient credits)
        from app.utils.storage import delete_run_files
        await asyncio.to_thread(delete_run_files, current_user.id, run_id)
        raise

    return _run_response(run)


async def _load_user_secret_values(db: AsyncSession, user_id: str, agent_org_id: str | None) -> set[str]:
    """Decrypt the secrets a run could have used so callers can redact them
    from outgoing debug traces: the user's own, and those of the organization
    owning the run's agent — the run's scope (core/org_scope), never the
    organization selected in the app. Returns plaintext values — keep in
    function scope only. See PRODUCTION_AUDIT SEC-H4."""
    from app.models.secret import Secret
    from app.utils.crypto import decrypt_api_key_async
    from sqlalchemy import or_

    scope = [Secret.user_id == user_id]
    if agent_org_id:
        scope.append(Secret.org_id == agent_org_id)

    result = await db.execute(
        select(Secret.encrypted_value).where(
            Secret.is_active.is_(True),
            or_(*scope),
        )
    )
    values: set[str] = set()
    for (enc,) in result.all():
        try:
            v = await decrypt_api_key_async(enc)
            if v:
                values.add(v)
        except Exception:
            continue
    return values


@runs_router.get("/{run_id}/trace", summary="Get debug trace for a run")
async def get_run_trace(
    run_id: str,
    current_user: User = Depends(require_scope("runs:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(Run).where(and_(Run.id == run_id, visible_runs(current_user.id)))
    )
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "RUN_NOT_FOUND", "message": "Run not found"},
        )

    if not run.debug_mode:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NOT_DEBUG_RUN", "message": "This run was not created with debug mode enabled"},
        )

    # SEC-H4: load the user's secret values and redact them from any debug
    # string before returning. Tool inputs are otherwise echoed verbatim,
    # including resolved {{SECRET_NAME}} values inside Bearer headers.
    agent_org_id = (await db.execute(select(Agent.org_id).where(Agent.id == run.agent_id))).scalar_one_or_none()
    # What the run could have used: its own person's secrets (whoever is looking).
    secret_values = await _load_user_secret_values(db, run.user_id, agent_org_id)

    def _redact(value):
        if isinstance(value, str):
            redacted = value
            for sec in secret_values:
                if sec and sec in redacted:
                    redacted = redacted.replace(sec, "[REDACTED_SECRET]")
            return redacted
        if isinstance(value, list):
            return [_redact(v) for v in value]
        if isinstance(value, dict):
            return {k: _redact(v) for k, v in value.items()}
        return value

    # Extract debug data from steps
    trace = []
    for step in (run.steps or []):
        trace_entry: dict = {
            "step": step.get("step"),
            "model": step.get("model"),
            "latency_ms": step.get("latency_ms"),
            "input_tokens": step.get("input_tokens"),
            "output_tokens": step.get("output_tokens"),
            "cost": step.get("cost"),
            "stop_reason": step.get("stop_reason"),
            "output": _redact(step.get("output")),
            "tool_calls": _redact(step.get("tool_calls", [])),
        }
        if step.get("debug"):
            trace_entry["debug"] = _redact(step["debug"])
        trace.append(trace_entry)

    return {
        "status": "success",
        "data": {
            "run_id": run.id,
            "debug_mode": run.debug_mode,
            "status": run.status,
            "total_tokens": run.total_tokens,
            "total_cost": float(run.total_cost),
            "duration_ms": run.duration_ms,
            "steps": trace,
        },
    }


@runs_router.get("/{run_id}/tree", summary="Get the agent-to-agent delegation tree for a run")
async def get_run_tree(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Locate the run and resolve the tree root (a run with no root_run_id IS the root).
    run = (
        await db.execute(
            select(Run.id, Run.root_run_id).where(
                and_(Run.id == run_id, visible_runs(current_user.id))
            )
        )
    ).first()
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "RUN_NOT_FOUND", "message": "Run not found"},
        )
    root_id = run.root_run_id or run.id

    # Whole tree (root + descendants), scoped to the caller. Uses idx_runs_root.
    rows = (
        await db.execute(
            select(
                Run.id, Run.agent_id, Run.parent_run_id, Run.depth, Run.status,
                Run.total_cost, Run.credits_used, Run.total_tokens, Run.created_at,
                Run.started_at, Run.completed_at, Run.duration_ms, Run.pipeline_step,
                func.substr(Run.task, 1, 300).label("task"), func.substr(Run.result, 1, 300).label("result"),
                Agent.name.label("agent_name"),
            )
            .outerjoin(Agent, Run.agent_id == Agent.id)
            .where(
                and_(
                    visible_runs(current_user.id),
                    or_(Run.root_run_id == root_id, Run.id == root_id),
                )
            )
            .order_by(Run.depth.asc(), Run.created_at.asc())
        )
    ).all()

    nodes = [
        {
            "id": r.id,
            "agent_id": r.agent_id,
            "agent_name": r.agent_name,
            "parent_run_id": r.parent_run_id,
            "depth": r.depth,
            "status": r.status,
            "total_cost": float(r.total_cost or 0),
            "credits_used": r.credits_used or 0,
            "total_tokens": r.total_tokens or 0,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            "duration_ms": r.duration_ms,
            "pipeline_step": r.pipeline_step,
            "parallel_group": None,
            # The task it was given and how its answer starts (the diagram's cards).
            "task": r.task,
            "result": r.result,
        }
        for r in rows
    ]
    groups = _side_by_side(rows, nodes)

    # The notes the tree's agents shared (tools/shared_state.py), long ones cut.
    from app.models.run_shared_state import RunSharedState
    notes = (await db.execute(
        select(RunSharedState).where(RunSharedState.root_run_id == root_id).order_by(RunSharedState.key)
    )).scalars().all() if any(n["id"] == root_id for n in nodes) else []
    return {
        "status": "success",
        "data": {
            "root_run_id": root_id,
            "node_count": len(nodes),
            "total_credits": sum(n["credits_used"] for n in nodes),
            "total_cost": round(sum(n["total_cost"] for n in nodes), 6),
            "nodes": nodes,
            "parallel_groups": groups,
            # A delegation tree's clock (core/collaboration.py): the root's
            # deadline and the time kept for it to answer after its sub-agents.
            "deadline_seconds": _tree_deadline(nodes),
            "fan_in_reserve_seconds": FAN_IN_RESERVE_SECONDS if _tree_deadline(nodes) else None,
            "shared_notes": [
                {"key": n.key, "value": n.value[:_NOTE_PREVIEW_CHARS], "truncated": len(n.value) > _NOTE_PREVIEW_CHARS,
                 "version": n.version, "written_by_agent": n.written_by_agent,
                 "written_by_run_id": n.written_by_run_id,
                 "updated_at": n.updated_at.isoformat() if n.updated_at else None}
                for n in notes
            ],
        },
    }


_NOTE_PREVIEW_CHARS = 2_000


def _tree_deadline(nodes: list[dict]) -> int | None:
    """The root's deadline when the tree has sub-agent runs (a multi-step
    agent's steps run on its own budget)."""
    if any(n["parent_run_id"] and n["pipeline_step"] is None for n in nodes):
        return TIMEOUT_SECONDS + COLLAB_TREE_BUDGET_SECONDS
    return None


def _side_by_side(rows: list[Any], nodes: list[dict]) -> list[dict]:
    """Runs of one parent whose running times overlapped: they ran at the same
    time (a coordinator's fan-out, a multi-step agent's parallel step). Each
    group: its runs, the time they took together (first start → last end)
    and what they would have taken one after another (the sum). Marks
    node["parallel_group"]."""
    now = datetime.now(timezone.utc)
    by_parent: dict[str, list[tuple[datetime, datetime, Any]]] = {}
    for r in rows:
        start = r.started_at or r.created_at
        if r.parent_run_id is None or start is None:
            continue
        end = r.completed_at or now
        by_parent.setdefault(r.parent_run_id, []).append((start, max(end, start), r))
    node_by_id = {n["id"]: n for n in nodes}
    groups: list[dict] = []
    for parent, spans in by_parent.items():
        spans.sort(key=lambda span: span[0])
        cluster: list[tuple[datetime, datetime, Any]] = []
        cluster_end: datetime | None = None

        def close() -> None:
            if len(cluster) < 2:
                return
            group_id = f"{parent}:{len(groups)}"
            for _s, _e, r in cluster:
                node_by_id[r.id]["parallel_group"] = group_id
            wall = max(e for _s, e, _r in cluster) - min(s for s, _e, _r in cluster)
            groups.append({
                "id": group_id, "parent_run_id": parent, "run_ids": [r.id for _s, _e, r in cluster],
                "wall_ms": round(wall.total_seconds() * 1000),
                "sum_ms": round(sum((e - s).total_seconds() for s, e, _r in cluster) * 1000),
                "running": any(r.completed_at is None for _s, _e, r in cluster),
            })

        for span in spans:
            if cluster and cluster_end is not None and span[0] < cluster_end:
                cluster.append(span)
                cluster_end = max(cluster_end, span[1])
            else:
                close()
                cluster, cluster_end = [span], span[1]
        close()
    return groups


@runs_router.post("/{run_id}/cancel", summary="Stop a run")
async def cancel_run(
    run_id: str,
    response: Response,
    current_user: User = Depends(require_scope("runs:create")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Stop one of your runs (core/run_cancel). One that hasn't started, or
    waits for an approval, stops now and costs nothing: 200, ``cancelled``.
    One that is working stops after the step it is on: 202, ``stopping`` — ask
    for the run until its status is ``cancelled``. Having called the model, it
    is charged as a finished run. A step of a multi-step run stops with it."""
    from datetime import timezone

    from app.core import run_cancel
    from app.models.approval_request import ApprovalRequest, ApprovalStatus
    from app.workers import tasks

    run = (await db.execute(select(Run).where(Run.id == run_id, own_runs(current_user.id)))).scalar_one_or_none()
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "RUN_NOT_FOUND", "message": "Run not found"})
    if run.parent_run_id:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "RUN_IS_A_STEP", "message": "This run is part of another run: stop that one"})
    if run.status in RunStatus.TERMINAL:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "RUN_FINISHED", "message": f"It has already ended ({run.status})"})

    # Not started, or waiting for a person: claimed and stopped here, at once.
    waiting = run.status == RunStatus.WAITING_APPROVAL
    claimed = (await db.execute(
        update(Run).where(Run.id == run.id, Run.status == run.status, Run.status.in_(
            (RunStatus.PENDING, RunStatus.WAITING_APPROVAL)))
        .values(status=RunStatus.CANCELLED, error_message="Stopped", resume_state=None,
                completed_at=datetime.now(timezone.utc))
        .returning(Run.id))).first()
    if claimed is None:
        # Working (or it just started): stop it after its current step.
        await run_cancel.request(run.id)
        logger.info("run_stop_requested run=%s user=%s", run.id, current_user.id)
        response.status_code = status.HTTP_202_ACCEPTED
        return {"status": "success", "data": {"id": run.id, "status": "stopping"}}

    await db.refresh(run)
    if waiting:
        # Its reservation goes back; the approval it waited for is no longer asked.
        await tasks.credits._refund_run_reservation(db, run)
        await db.execute(update(ApprovalRequest).where(
            ApprovalRequest.run_id == run.id, ApprovalRequest.status == ApprovalStatus.PENDING,
        ).values(status=ApprovalStatus.EXPIRED))
    from app.models.chat import ChatMessage
    message_id = (await db.execute(
        select(ChatMessage.id).where(ChatMessage.run_id == run.id).limit(1))).scalar_one_or_none()
    if message_id:
        await tasks.chat_history._finalize_chat_message(db, message_id, run)
    await db.commit()
    logger.info("run_cancelled run=%s user=%s was=%s", run.id, current_user.id,
                "waiting_approval" if waiting else "pending")
    try:
        from app.core.redis_client import get_redis
        await tasks.infra._make_emit(await get_redis(), run.id)("done", {"status": RunStatus.CANCELLED, "result": "Stopped"})
    except Exception:
        logger.warning("run_cancel_emit_failed run=%s", run.id, exc_info=True)
    await tasks.agent_run._after_run(run.id)  # its batch, eval or schedule hears it ended
    if run.origin != tasks.EVAL_ORIGIN:  # a webhook that asked for "cancelled" hears it too
        agent = await db.get(Agent, run.agent_id)
        if agent is not None:
            await tasks.webhooks._send_webhook_callback(db, run, agent, message_id)
    return {"status": "success", "data": {"id": run.id, "status": RunStatus.CANCELLED}}


@runs_router.post("/{run_id}/rerun", status_code=status.HTTP_201_CREATED, summary="Re-run a failed/timed out run", response_model=RunResponse)
async def rerun(
    run_id: str,
    request: Request,
    current_user: User = Depends(require_scope("runs:create")),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(run_rate_limit),
) -> dict:
    result = await db.execute(
        select(Run).where(and_(Run.id == run_id, own_runs(current_user.id)))
    )
    original = result.scalar_one_or_none()
    if not original:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "RUN_NOT_FOUND", "message": "Run not found"},
        )

    if original.status not in (RunStatus.ERROR, RunStatus.TIMEOUT):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "RUN_NOT_FAILED", "message": "Only failed or timed out runs can be re-run"},
        )
    # Only a run that stands on its own (docs/RUNS_UI_PLAN.md Q2): a step's run
    # would lose its place in the run that made it, a chat turn its
    # conversation, an eval's case its suite, a widget visitor's question its visitor.
    run_source = (await db.execute(select(_source_of_run()).where(Run.id == original.id))).scalar_one()
    if run_source in _NOT_ON_ITS_OWN:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "RUN_NOT_ON_ITS_OWN", "message": _NOT_ON_ITS_OWN[run_source]})

    # Copy upload attachments — files remain at original storage_path ({user_id}/{original_run_id}/...).
    # Safe because run files are only deleted via explicit delete_run_files, not on TTL.
    upload_attachments = [a for a in (original.attachments or []) if a.get("source") == "upload"]

    # Re-validate tier image limits — user may have downgraded since original run
    image_limits = get_image_limits(current_user.tier)
    image_atts = [a for a in upload_attachments if a.get("content_type", "") in IMAGE_CONTENT_TYPES]
    if len(image_atts) > image_limits["max_images"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "IMAGE_LIMIT_EXCEEDED",
                "message": (
                    f"Original run had {len(image_atts)} image(s); your '{current_user.tier}' plan "
                    f"now allows {image_limits['max_images']}. Upgrade or start a new run with fewer images."
                ),
                "tier": current_user.tier,
                "max_images": image_limits["max_images"],
            },
        )
    max_bytes = image_limits["max_image_size_mb"] * 1024 * 1024
    for a in image_atts:
        if (a.get("size") or 0) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "IMAGE_SIZE_EXCEEDED",
                    "message": (
                        f"Image '{a.get('filename')}' exceeds the {image_limits['max_image_size_mb']}MB "
                        f"limit for the '{current_user.tier}' plan."
                    ),
                    "tier": current_user.tier,
                    "max_image_size_mb": image_limits["max_image_size_mb"],
                },
            )

    # Re-validate tier audio limits — user may have downgraded since original run
    audio_limits = get_audio_limits(current_user.tier)
    audio_atts = [a for a in upload_attachments if a.get("content_type", "") in AUDIO_CONTENT_TYPES]
    if len(audio_atts) > audio_limits["max_audio"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "AUDIO_LIMIT_EXCEEDED",
                "message": (
                    f"Original run had {len(audio_atts)} audio file(s); your '{current_user.tier}' plan "
                    f"now allows {audio_limits['max_audio']}. Upgrade or start a new run with fewer audio files."
                ),
                "tier": current_user.tier,
                "max_audio": audio_limits["max_audio"],
            },
        )

    run = await _preflight_and_create_run(
        original.agent_id, original.task, current_user, db,
        attachments=upload_attachments or None,
        mode=original.mode or "standard", research=original.research, signed_in=memory.signed_in(request),
    )
    logger.info("rerun user=%s original=%s new=%s", current_user.id, run_id, run.id)
    return _run_response(run)


@runs_router.get("", summary="List runs with cursor pagination", response_model=RunListResponse)
async def list_runs(
    cursor: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
    agent_id: str | None = Query(default=None, max_length=50),
    run_status: str | None = Query(default=None, alias="status", max_length=20, description="Filter by status: pending, running, success, error, timeout — or failed: error or timeout"),
    reason: Literal["time_limit", "provider_quota", "provider_busy", "model_rejected", "out_of_credits", "step_limit",
                    "tools_unavailable", "other"] | None = Query(
        default=None, description="Why it failed (core/run_reasons): only failed runs with this reason"),
    model: str | None = Query(default=None, max_length=100),
    date_from: str | None = Query(default=None, max_length=30),
    date_to: str | None = Query(default=None, max_length=30),
    include_evals: bool = Query(default=False, description="Also list the runs eval suites made"),
    schedule_id: str | None = Query(default=None, max_length=50, description="Only the runs of this schedule"),
    batch_id: str | None = Query(default=None, max_length=50, description="Only the runs of this list (batch)"),
    session_id: str | None = Query(default=None, max_length=50, description="Only the turns of this conversation"),
    q: str | None = Query(default=None, max_length=200, description="Only runs whose task contains this text"),
    source: Literal["manual", "chat", "schedule", "batch", "step", "widget", "webhook", "api"] | None = Query(
        default=None, description="Only runs from there. Default: all but step runs (they show under the run that made them)"),
    everyone: bool = Query(default=False, description=(
        "With agent_id: everyone's runs on it — for those who manage it (core/run_access)")),
    current_user: User = Depends(require_scope("runs:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Your runs, on agents you still have access to; with everyone, on an agent
    # you manage: everyone's.
    base_filter = own_runs(current_user.id)
    if everyone:
        if not agent_id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, {
                "code": "AGENT_REQUIRED", "message": "everyone needs an agent_id"})
        await get_owned_agent(agent_id, current_user.id, db, need=Access.MANAGE)
        base_filter = Run.agent_id == agent_id

    # Shared filters (applied to both counts and main query)
    shared_filters = []
    if not include_evals:
        # An eval's case runs are measurements, shown in the Evals tab — not
        # among the runs people started.
        shared_filters.append(Run.origin.is_distinct_from("eval"))
    if agent_id:
        shared_filters.append(Run.agent_id == agent_id)
    if schedule_id:
        shared_filters.append(Run.schedule_id == schedule_id)
    if batch_id:
        shared_filters.append(Run.batch_id == batch_id)
    if session_id:
        shared_filters.append(_session_of_run() == session_id)
    if q and q.strip():
        from app.utils.query_helpers import escape_like
        shared_filters.append(Run.task.ilike(f"%{escape_like(q.strip())}%"))
    if source:
        shared_filters.append(_source_of_run() == source)
    else:
        # A step's run shows under the run that made it (docs/RUNS_UI_PLAN.md Q1).
        shared_filters.append(Run.parent_run_id.is_(None))
    if model:
        shared_filters.append(Run.model_used == model)
    if date_from:
        try:
            shared_filters.append(Run.created_at >= _moment(date_from))
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_DATE", "message": "Invalid date_from format. Use ISO 8601."},
            )
    if date_to:
        try:
            # A day (YYYY-MM-DD) is all of it: up to the next day's start.
            shared_filters.append(Run.created_at < _moment(date_to, end=True) if len(date_to) == 10
                                  else Run.created_at <= _moment(date_to))
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_DATE", "message": "Invalid date_to format. Use ISO 8601."},
            )

    if reason:
        from app.core.run_reasons import reason_sql
        shared_filters.append(reason_sql() == reason)
    if run_status and run_status not in _VALID_RUN_STATUSES and run_status != "failed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_STATUS", "message": f"Invalid status. Must be one of: {', '.join(sorted(_VALID_RUN_STATUSES))}"},
        )

    # Status counts query
    counts_query = (
        select(Run.status, func.count().label("count"))
        .where(base_filter)
        .group_by(Run.status)
    )
    for f in shared_filters:
        counts_query = counts_query.where(f)
    counts_result = await db.execute(counts_query)
    counts = {row.status: row.count for row in counts_result.all()}

    # Total count — derive from status counts when possible
    if run_status:
        total_query = select(func.count()).select_from(Run).where(base_filter)
        for f in shared_filters:
            total_query = total_query.where(f)
        total_query = total_query.where(_status_is(run_status))
        total = (await db.execute(total_query)).scalar() or 0
    else:
        total = sum(counts.values())

    # Main query — defer heavy columns not needed for list view
    query = (
        select(Run, Agent.name.label("agent_name"), _source_of_run().label("source"),
               _session_of_run().label("session_id"))
        .options(defer(Run.steps), defer(Run.result))
        .outerjoin(Agent, Run.agent_id == Agent.id)
        .where(base_filter)
        .order_by(Run.created_at.desc(), Run.id.desc())
        .limit(limit + 1)
    )

    for f in shared_filters:
        query = query.where(f)

    if run_status:
        query = query.where(_status_is(run_status))

    if cursor:
        cursor_ts, cursor_id = decode_cursor(cursor)
        query = query.where(
            or_(
                Run.created_at < cursor_ts,
                and_(Run.created_at == cursor_ts, Run.id < cursor_id),
            )
        )

    result = await db.execute(query)
    rows = result.all()

    has_more = len(rows) > limit
    items = rows[:limit]
    next_cursor = encode_cursor(items[-1][0].created_at, items[-1][0].id) if has_more and items else None

    names = await _names_of_others(db, {row[0].user_id for row in items}, current_user.id)
    # Runs of these that called sub-agents (delegation, not a multi-step agent's
    # steps): how many, so the list can show the team under its run.
    sub_agents = dict((await db.execute(
        select(Run.parent_run_id, func.count())
        .where(Run.parent_run_id.in_([row[0].id for row in items]), Run.pipeline_step.is_(None))
        .group_by(Run.parent_run_id)
    )).all()) if items else {}
    data = []
    for run, agent_name, run_source, session_id in items:
        d = RunListOut.model_validate(run).model_dump()
        d["agent_name"] = agent_name
        d["run_by"] = names.get(run.user_id)
        d["source"], d["session_id"] = run_source, session_id
        d["sub_agent_runs"] = sub_agents.get(run.id, 0)
        data.append(d)

    return {
        "status": "success",
        "data": data,
        "meta": {
            "next_cursor": next_cursor,
            "total": total,
            "counts": counts,
        },
    }


@runs_router.get("/{run_id}", summary="Get run details by ID", response_model=RunResponse)
async def get_run(
    run_id: str,
    current_user: User = Depends(require_scope("runs:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(Run, Agent.name.label("agent_name"), _source_of_run().label("source"),
               _session_of_run().label("session_id"))
        .outerjoin(Agent, Run.agent_id == Agent.id)
        .where(and_(Run.id == run_id, visible_runs(current_user.id)))
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "RUN_NOT_FOUND", "message": "Run not found"},
        )
    run, agent_name, run_source, session_id = row
    # Is this run part of an agent-to-agent delegation tree? A child has
    # root_run_id set; a coordinator root has children. The frontend uses this to
    # avoid fetching /tree for ordinary runs. EXISTS uses idx_runs_parent.
    is_tree_node = run.root_run_id is not None
    if not is_tree_node:
        is_tree_node = bool(
            (await db.execute(select(sa_exists().where(Run.parent_run_id == run.id)))).scalar()
        )
    resp = _run_response(run, agent_name)
    resp["data"]["run_by"] = (await _names_of_others(db, {run.user_id}, current_user.id)).get(run.user_id)
    resp["data"]["is_tree_node"] = is_tree_node
    resp["data"]["source"], resp["data"]["session_id"] = run_source, session_id
    resp["data"]["waited_ms"] = await _waited_for_approval_ms(db, run.id)
    if run.prompt_template_id:
        from app.api.v1.prompt_templates import visible_templates
        from app.models.prompt_template import PromptTemplate
        resp["data"]["prompt_name"] = (await db.execute(select(PromptTemplate.name).where(
            PromptTemplate.id == run.prompt_template_id, await visible_templates(db, current_user)))
        ).scalar_one_or_none()
    if run.mode == "pipeline" and run.pipeline:
        resp["data"].update(await _pipeline_detail(db, run))
    return resp


# How much of a step run's result the parent run's page gets (the page shows
# a few lines; the step run's own page has all of it).
_STEP_RESULT_PREVIEW = 600


async def _pipeline_detail(db: AsyncSession, run: Run) -> dict:
    """Of a multi-step agent's run: its steps with agent names, where it is,
    what its steps cost, and the runs they made (oldest first, without their
    own step-by-step records — each has its own page)."""
    steps = [dict(step) for step in run.pipeline.get("steps") or []]
    refs = [ref for step in steps for ref in (step, *(step.get("branches") or [])) if ref.get("agent_id")]
    children = (await db.execute(
        select(
            Run.id, Run.agent_id, Run.status, Run.result, Run.error_message, Run.duration_ms,
            Run.credits_used, Run.total_cost, Run.pipeline_step, Run.created_at,
        # Its direct children are its steps' runs. (pipeline_step is missing on
        # those made before runs recorded their step.)
        ).where(Run.parent_run_id == run.id)
        .order_by(Run.created_at, Run.id).limit(300)
    )).all()
    agent_ids = {ref["agent_id"] for ref in refs} | {c.agent_id for c in children} | {run.agent_id}
    rows = (await db.execute(
        select(Agent.id, Agent.name, Agent.user_id, Agent.org_id).where(Agent.id.in_(agent_ids)))).all()
    names = {row.id: row.name for row in rows}
    me = next((row for row in rows if row.id == run.agent_id), None)
    # Agents that belong with it (core/agent_access.step_space): its organization's, or its owner's own.
    theirs = {row.id for row in rows if me and (
        row.org_id == me.org_id if me.org_id else (row.org_id is None and row.user_id == me.user_id))}
    for ref in refs:
        # Steps saved before "a step runs only agents that belong with it" was
        # enforced may name an agent from elsewhere: its name is not shown.
        ref["agent_name"] = names[ref["agent_id"]] if ref["agent_id"] in theirs else "Unknown agent"
    return {
        "pipeline_view": {
            "steps": steps,
            "current_step": run.pipeline.get("current_step", 0),
            "total_steps": run.pipeline.get("total_steps", len(steps)),
            "credits": run.pipeline.get("credits", 0),
            "cost": run.pipeline.get("cost", 0.0),
            # Steps that didn't run because their condition wasn't met (or that failed and were passed over).
            "skipped": run.pipeline.get("skipped") or [],
        },
        "child_runs": [
            {
                "id": c.id, "agent_id": c.agent_id, "agent_name": names.get(c.agent_id), "status": c.status,
                "result": (c.result or "")[:_STEP_RESULT_PREVIEW] or None,
                "error_message": c.error_message, "duration_ms": c.duration_ms,
                "credits_used": c.credits_used, "total_cost": float(c.total_cost or 0),
                "step": c.pipeline_step, "created_at": c.created_at,
            }
            for c in children
        ],
    }


@runs_router.patch("/{run_id}/rating", summary="Rate a run (thumbs up/down)", response_model=RunResponse)
async def update_run_rating(
    run_id: str,
    body: RunRatingUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(run_rating_rate_limit),
) -> dict:
    result = await db.execute(
        select(Run, Agent.name.label("agent_name"))
        .outerjoin(Agent, Run.agent_id == Agent.id)
        .where(and_(Run.id == run_id, own_runs(current_user.id)))
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "RUN_NOT_FOUND", "message": "Run not found"},
        )
    run, agent_name = row

    if run.status not in RunStatus.TERMINAL:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "RUN_NOT_COMPLETE", "message": "Can only rate completed runs"},
        )

    run.rating = body.rating
    run.feedback = body.feedback.model_dump() if body.feedback and body.rating == -1 else None
    await db.commit()
    await db.refresh(run)
    return _run_response(run, agent_name)


def _render_markdown(run: Run, agent_name: str | None) -> str:
    """Render a completed run as a Markdown report."""
    lines: list[str] = ["# Run Report\n"]

    lines.append(f"**Agent:** {agent_name or 'Unknown'}")
    lines.append(f"**Task:** {run.task}")
    lines.append(f"**Status:** {run.status}")
    if run.model_used:
        lines.append(f"**Model:** {run.model_used}")
    if run.created_at:
        lines.append(f"**Created:** {run.created_at.isoformat()}")
    if run.completed_at:
        lines.append(f"**Completed:** {run.completed_at.isoformat()}")
    if run.duration_ms:
        lines.append(f"**Duration:** {run.duration_ms}ms")

    metrics = []
    if run.total_tokens:
        metrics.append(f"**Tokens:** {run.total_tokens:,}")
    if run.total_cost:
        metrics.append(f"**Cost:** ${float(run.total_cost):.6f}")
    if run.credits_used:
        metrics.append(f"**Credits:** {run.credits_used}")
    if metrics:
        lines.append(" | ".join(metrics))

    steps = run.steps or []
    if steps:
        lines.append("\n---\n")
        lines.append(f"## Execution Steps ({len(steps)} steps)\n")

        for step in steps:
            step_num = step.get("step", "?")
            model = step.get("model", "")
            tokens = step.get("tokens", 0)
            latency = step.get("latency_ms")
            cost = step.get("cost")

            header_parts = [f"### Step {step_num}"]
            if model:
                header_parts.append(model)
            header_parts.append(f"{tokens} tokens")
            if latency:
                header_parts.append(f"{latency}ms")
            if cost:
                header_parts.append(f"${cost:.6f}")
            lines.append(" — ".join(header_parts) + "\n")

            input_tok = step.get("input_tokens")
            output_tok = step.get("output_tokens")
            if input_tok or output_tok:
                lines.append(f"**Metrics:** {input_tok or 0} in / {output_tok or 0} out\n")

            output = step.get("output", "")
            if output:
                lines.append("**Output:**")
                lines.append(f"{output}\n")

            for tc in step.get("tool_calls", []):
                tc_status = "Error" if tc.get("is_error") else "OK"
                lines.append(f"#### Tool: {tc.get('name', 'unknown')} — {tc_status}\n")
                tc_input = tc.get("input", {})
                if tc_input:
                    lines.append("**Input:**")
                    lines.append(f"```json\n{json.dumps(tc_input, indent=2, default=str)}\n```\n")
                tc_result = tc.get("result", "")
                if tc_result:
                    lines.append("**Result:**")
                    lines.append(f"```\n{tc_result}\n```\n")

    if run.result:
        lines.append("\n---\n")
        lines.append("## Result\n")
        lines.append(run.result)

    if run.error_message:
        lines.append("\n---\n")
        lines.append("## Error\n")
        lines.append(run.error_message)

    return "\n".join(lines) + "\n"


@runs_router.get("/{run_id}/export", summary="Export run as Markdown or JSON")
async def export_run(
    run_id: str,
    format: Literal["markdown", "json", "pdf"] = Query(default="markdown"),
    current_user: User = Depends(require_scope("runs:read")),
    db: AsyncSession = Depends(get_db),
) -> Response:
    result = await db.execute(
        select(Run, Agent.name.label("agent_name"))
        .outerjoin(Agent, Run.agent_id == Agent.id)
        .where(and_(Run.id == run_id, visible_runs(current_user.id)))
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "RUN_NOT_FOUND", "message": "Run not found"},
        )
    run, agent_name = row

    if run.status in RunStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "RUN_NOT_COMPLETE", "message": "Cannot export a run that is still in progress"},
        )

    short_id = run_id[:8]

    if format == "json":
        data = RunOut.model_validate(run).model_dump(mode="json")
        data["agent_name"] = agent_name
        content = json.dumps(data, indent=2, default=str)
        return Response(
            content=content,
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="run-{short_id}.json"'},
        )

    if format == "pdf":
        # The result as a document — for a research run, the report itself.
        if not run.result:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "NO_RESULT", "message": "This run has no result to export as PDF"},
            )
        from app.utils.pdf_export import PdfUnavailable, render_pdf
        title = (run.result.lstrip().splitlines()[0].lstrip("# ").strip()
                 if run.result.lstrip().startswith("# ") else run.task)[:200]
        subtitle = " · ".join(p for p in (
            f"Deep research · {(run.research or {}).get('depth', 'quick')}" if run.mode == "research" else None,
            agent_name,
        ) if p)
        try:
            pdf = await asyncio.to_thread(render_pdf, run.result, title=title, subtitle=subtitle)
        except PdfUnavailable as exc:
            logger.error("pdf_export_unavailable: %s", exc)  # the fix is for the operator
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={"code": "PDF_UNAVAILABLE", "message": "PDF export isn't available right now. Try Markdown export instead."},
            )
        return Response(
            content=pdf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="run-{short_id}.pdf"'},
        )

    md = _render_markdown(run, agent_name)
    return Response(
        content=md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="run-{short_id}.md"'},
    )


def _extract_ws_token(websocket: WebSocket, query_token: str | None) -> str | None:
    """Extract auth token from WS subprotocol or fall back to query param.

    Browsers cannot set custom headers on WebSocket connects, so the protocol
    list (Sec-WebSocket-Protocol) is the only header-like channel available.
    Convention: send `bearer.<JWT>` as a subprotocol; the query-string form
    is kept for backward compatibility but logs the JWT to server access logs
    and referer headers. See PRODUCTION_AUDIT FE-2.
    """
    proto_header = websocket.headers.get("sec-websocket-protocol", "")
    for proto in (p.strip() for p in proto_header.split(",")):
        if proto.startswith("bearer."):
            return proto[len("bearer."):]
    return query_token


async def _ws_authenticate(websocket: WebSocket, token: str) -> str | None:
    """Shared WebSocket auth: origin check, JWT decode, rate limit.

    Returns user_id on success, None on failure (connection already closed).
    """
    origin = websocket.headers.get("origin", "")
    allowed = get_settings().ALLOWED_ORIGINS
    if not origin or origin not in allowed:
        await websocket.close(code=4403)
        return None

    try:
        payload = decode_token(token)
    except HTTPException:
        await websocket.close(code=4401)
        return None

    if payload.get("type") != "access":
        await websocket.close(code=4401)
        return None

    # Check JTI blacklist (single-token revocation)
    jti = payload.get("jti")
    if jti and await is_token_blacklisted(jti):
        await websocket.close(code=4401)
        return None

    user_id: str = payload["sub"]

    # Check user-level revocation (ban/password-reset invalidates all tokens)
    token_iat = payload.get("iat", 0)
    if await is_user_tokens_revoked(user_id, token_iat):
        await websocket.close(code=4401)
        return None

    # If the client used the subprotocol auth path, echo the selected protocol
    # so the browser accepts the handshake. Otherwise plain accept.
    proto_header = websocket.headers.get("sec-websocket-protocol", "")
    chosen_proto: str | None = None
    for proto in (p.strip() for p in proto_header.split(",")):
        if proto.startswith("bearer."):
            chosen_proto = proto
            break
    if chosen_proto:
        await websocket.accept(subprotocol=chosen_proto)
    else:
        await websocket.accept()

    try:
        await check_rate_limit(f"rl:ws:{user_id}", limit=20, window_seconds=60)
    except HTTPException:
        await websocket.close(code=4429)
        return None

    return user_id


async def _ws_subscribe_and_forward(
    websocket: WebSocket, channel: str, timeout: int, close_on_done: bool = True,
    transform: Callable[[dict], str | None] | None = None,
) -> None:
    """Subscribe to a Redis Pub/Sub channel and forward events to the WebSocket.

    By default the loop stops once it forwards a ``done`` event (per-run streams
    end when the run finishes). Pass ``close_on_done=False`` for long-lived
    channels (e.g. a per-user notification stream) that should stay open until
    the client disconnects or the timeout elapses.

    *transform*: what is sent for each event (parsed), or None to send nothing
    — for a stream a stranger watches (core/widgets.visitor_event).
    """
    async def send(raw: str, event: dict | None = None) -> None:
        if transform is None:
            await websocket.send_text(raw)
            return
        try:
            event = event if event is not None else json.loads(raw)
        except json.JSONDecodeError:
            return
        out = transform(event)
        if out is not None:
            await websocket.send_text(out)

    ws_active_connections.inc()
    try:
        from app.core import run_events
        redis = await get_pubsub_redis()
        async with asyncio.timeout(timeout):
            async with redis.pubsub() as ps:
                # Subscribe first, then replay what was published before (a run
                # streams from the moment the worker starts; the client connects
                # a little later) — live events already in the log are skipped
                # by their seq, so nothing is lost and nothing is sent twice.
                await ps.subscribe(channel)
                last_seq = 0
                try:
                    for message in await run_events.backlog(redis, channel):
                        last_seq = run_events.seq_of(message) or last_seq
                        await send(message)
                        if close_on_done and '"event": "done"' in message[:80]:
                            return
                    async for message in ps.listen():
                        if message["type"] != "message":
                            continue
                        data = message["data"]
                        seq = run_events.seq_of(data)
                        if seq is not None:
                            if seq <= last_seq:
                                continue
                            last_seq = seq
                        try:
                            event_payload = json.loads(data)
                        except json.JSONDecodeError:
                            logger.warning("Malformed JSON from Redis pubsub: %s", data[:200])
                            continue
                        await send(data, event_payload)
                        if close_on_done and event_payload.get("event") == "done":
                            break
                except WebSocketDisconnect:
                    pass
    except TimeoutError:
        await websocket.close(code=1001)
    except Exception:
        logger.exception("WebSocket subscribe error on channel=%s", channel)
        await websocket.close(code=1011)
    finally:
        ws_active_connections.dec()


@runs_router.websocket("/{run_id}/ws")
async def run_ws(
    run_id: str,
    websocket: WebSocket,
    token: str | None = Query(default=None),
) -> None:
    request_id_var.set(f"ws-{token_hex(6)}")
    extracted = _extract_ws_token(websocket, token)
    if not extracted:
        await websocket.close(code=4401)
        return
    user_id = await _ws_authenticate(websocket, extracted)
    if not user_id:
        return

    async with AsyncSessionFactory() as db:
        user_result = await db.execute(
            select(User.is_active).where(User.id == user_id)
        )
        is_active = user_result.scalar_one_or_none()
        if not is_active:
            await websocket.close(code=4401)
            return

        result = await db.execute(
            select(Run).where(and_(Run.id == run_id, visible_runs(user_id)))
        )
        run = result.scalar_one_or_none()
        if not run:
            await websocket.close(code=4404)
            return

        if run.status in _DONE_STATUSES:
            msg = json.dumps({
                "event": "done",
                "data": {"status": run.status, "result": run.result or run.error_message or ""},
            })
            await websocket.send_text(msg)
            await websocket.close()
            return

    await _ws_subscribe_and_forward(websocket, f"run:{run_id}", TIMEOUT_SECONDS + 30)


