import asyncio
import json
import logging
from secrets import token_hex

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select, and_, or_, update

from app.api.deps import require_scope
from app.config import get_settings
from app.core.database import AsyncSessionFactory, get_db
from app.core.rate_limit import run_rate_limit
from app.core.logging_config import request_id_var
from app.core.metrics import ws_active_connections
from app.core.redis_client import get_redis, get_pubsub_redis
from app.models.agent import Agent
from app.models.run import Run, RunStatus
from app.models.user import User
from app.models.user_api_key import UserApiKey
from app.models.workflow import Workflow
from app.models.workflow_run import WorkflowRun
from app.schemas.responses import (
    WorkflowListResponse,
    WorkflowResponse,
    WorkflowRunListResponse,
    WorkflowRunResponse,
)
from app.schemas.workflow import WorkflowCreate, WorkflowOut, WorkflowRunCreate, WorkflowRunOut, WorkflowUpdate
from app.utils.pagination import encode_cursor, decode_cursor

logger = logging.getLogger(__name__)

workflows_router = APIRouter()
workflow_runs_router = APIRouter()


def _collect_agent_ids(steps: list[dict]) -> list[str]:
    """Every agent id referenced by a workflow's steps — agent steps plus each
    branch of parallel steps. Used for ownership validation and the run-time
    concurrency/credit pre-check."""
    ids: list[str] = []
    for s in steps:
        st = s.get("step_type", "agent")
        if st == "agent" and s.get("agent_id"):
            ids.append(s["agent_id"])
        elif st == "parallel":
            for b in (s.get("branches") or []):
                if b.get("agent_id"):
                    ids.append(b["agent_id"])
    return ids


# ── Workflow CRUD ─────────────────────────────────────────────


@workflows_router.get("", summary="List workflows", response_model=WorkflowListResponse)
async def list_workflows(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_scope("workflows:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    base_filter = and_(Workflow.user_id == current_user.id, Workflow.is_active == True)  # noqa: E712

    query = (
        select(Workflow)
        .where(base_filter)
        .order_by(Workflow.created_at.desc(), Workflow.id.desc())
        .limit(limit + 1)
    )

    if cursor:
        cursor_ts, cursor_id = decode_cursor(cursor)
        query = query.where(
            or_(
                Workflow.created_at < cursor_ts,
                and_(Workflow.created_at == cursor_ts, Workflow.id < cursor_id),
            )
        )

    total = (await db.execute(
        select(func.count()).select_from(Workflow).where(base_filter)
    )).scalar() or 0

    result = await db.execute(query)
    workflows = result.scalars().all()

    has_more = len(workflows) > limit
    items = workflows[:limit]
    next_cursor = encode_cursor(items[-1].created_at, items[-1].id) if has_more and items else None

    # Resolve agent names for all steps
    data = [WorkflowOut.model_validate(w).model_dump() for w in items]
    data = await _enrich_steps_with_agent_names(db, data)

    return {
        "status": "success",
        "data": data,
        "meta": {"next_cursor": next_cursor, "total": total},
    }


@workflows_router.post("", status_code=status.HTTP_201_CREATED, summary="Create a workflow", response_model=WorkflowResponse)
async def create_workflow(
    body: WorkflowCreate,
    current_user: User = Depends(require_scope("workflows:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Validate that all referenced agents (incl. parallel branches) belong to user
    step_dicts = [s.model_dump() for s in body.steps]
    agent_ids = _collect_agent_ids(step_dicts)
    if agent_ids:
        result = await db.execute(
            select(Agent.id).where(
                Agent.id.in_(agent_ids),
                Agent.user_id == current_user.id,
                Agent.is_active == True,  # noqa: E712
            )
        )
        found_ids = {row[0] for row in result.all()}
        missing = set(agent_ids) - found_ids
        if missing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_AGENT", "message": f"Agent(s) not found: {', '.join(missing)}"},
            )

    workflow = Workflow(
        user_id=current_user.id,
        name=body.name,
        description=body.description,
        steps=step_dicts,
    )
    db.add(workflow)
    await db.commit()
    await db.refresh(workflow)

    return await _workflow_response(db, workflow)


@workflows_router.get("/{workflow_id}", summary="Get workflow", response_model=WorkflowResponse)
async def get_workflow(
    workflow_id: str,
    current_user: User = Depends(require_scope("workflows:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    workflow = await _get_owned_workflow(workflow_id, current_user.id, db)
    return await _workflow_response(db, workflow)


@workflows_router.put("/{workflow_id}", summary="Update workflow", response_model=WorkflowResponse)
async def update_workflow(
    workflow_id: str,
    body: WorkflowUpdate,
    current_user: User = Depends(require_scope("workflows:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    workflow = await _get_owned_workflow(workflow_id, current_user.id, db)

    update_data = body.model_dump(exclude_unset=True)

    if "steps" in update_data and update_data["steps"] is not None:
        # Validate all referenced agents (incl. parallel branches) belong to user
        step_dicts = [s.model_dump() for s in body.steps]  # type: ignore[union-attr]
        agent_ids = _collect_agent_ids(step_dicts)
        if agent_ids:
            result = await db.execute(
                select(Agent.id).where(
                    Agent.id.in_(agent_ids),
                    Agent.user_id == current_user.id,
                    Agent.is_active == True,  # noqa: E712
                )
            )
            found_ids = {row[0] for row in result.all()}
            missing = set(agent_ids) - found_ids
            if missing:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"code": "INVALID_AGENT", "message": f"Agent(s) not found: {', '.join(missing)}"},
                )
        update_data["steps"] = step_dicts

    for field, value in update_data.items():
        setattr(workflow, field, value)

    await db.commit()
    await db.refresh(workflow)

    return await _workflow_response(db, workflow)


@workflows_router.delete("/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete workflow")
async def delete_workflow(
    workflow_id: str,
    current_user: User = Depends(require_scope("workflows:write")),
    db: AsyncSession = Depends(get_db),
) -> None:
    workflow = await _get_owned_workflow(workflow_id, current_user.id, db)
    workflow.is_active = False
    await db.commit()


# ── Workflow Runs ─────────────────────────────────────────────


@workflows_router.post(
    "/{workflow_id}/run",
    status_code=status.HTTP_201_CREATED,
    summary="Start a workflow run",
    response_model=WorkflowRunResponse,
)
async def start_workflow_run(
    workflow_id: str,
    body: WorkflowRunCreate,
    current_user: User = Depends(require_scope("workflows:run")),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(run_rate_limit),
) -> dict:
    workflow = await _get_owned_workflow(workflow_id, current_user.id, db)

    if not workflow.steps:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_STEPS", "message": "Workflow has no steps defined"},
        )

    engine = get_settings().WORKFLOW_ENGINE
    if engine != "langgraph" and any(s.get("step_type") == "approval" for s in workflow.steps):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "APPROVAL_STEPS_UNAVAILABLE",
                    "message": "Approval steps aren't available on this server yet"},
        )

    # Credit pre-check — check BYOK keys match providers needed by workflow agents
    from app.core.llm_router import get_credit_cost, get_provider

    # All agent occurrences = total runs (parallel branches may reuse an agent,
    # so agent_ids can contain duplicates — each is one run).
    agent_ids = _collect_agent_ids(workflow.steps)
    distinct_ids = set(agent_ids)
    agents_result = await db.execute(
        select(Agent.id, Agent.model_preference).where(
            Agent.id.in_(distinct_ids),
            Agent.user_id == current_user.id,
            Agent.is_active == True,  # noqa: E712
        )
    ) if distinct_ids else None
    pref_map = {row[0]: row[1] for row in agents_result.all()} if agents_result else {}

    if len(pref_map) != len(distinct_ids):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_AGENTS", "message": "Some agents are inactive or not owned by you"},
        )

    def _provider_for(aid: str) -> str:
        pref = pref_map.get(aid, "auto")
        if pref in ("auto", ""):
            return "anthropic"
        try:
            return get_provider(pref)
        except ValueError:
            return "anthropic"

    # Providers needed across all runs (incl. parallel branches)
    needed_providers: set[str] = {_provider_for(aid) for aid in agent_ids}

    # Check which needed providers have BYOK keys
    byok_result = await db.execute(
        select(UserApiKey.provider).where(
            UserApiKey.user_id == current_user.id,
            UserApiKey.provider.in_(needed_providers),
            UserApiKey.is_active == True,  # noqa: E712
        )
    ) if needed_providers else None
    byok_providers = {row[0] for row in byok_result.all()} if byok_result else set()

    # Count runs without BYOK coverage (per occurrence, so parallel counts each)
    non_byok_steps = sum(1 for aid in agent_ids if _provider_for(aid) not in byok_providers)

    if non_byok_steps > 0:
        min_cost = get_credit_cost("claude-haiku-4-5-20251001") * non_byok_steps
        if current_user.credits < min_cost:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail={"code": "INSUFFICIENT_CREDITS", "message": f"Need at least {min_cost} credits for {non_byok_steps} steps without BYOK keys"},
            )

    # Concurrent run limit — workflow steps spawn individual runs
    from app.core.llm_router import get_concurrent_limit
    concurrent_limit = get_concurrent_limit(current_user.tier)
    active_count_result = await db.execute(
        select(func.count()).select_from(Run).where(
            and_(Run.user_id == current_user.id, Run.status.in_(RunStatus.ACTIVE))
        )
    )
    active_runs = active_count_result.scalar() or 0
    if active_runs + len(agent_ids) > concurrent_limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "CONCURRENT_LIMIT_EXCEEDED",
                "message": f"Workflow needs {len(agent_ids)} runs but only {concurrent_limit - active_runs} slots available on {current_user.tier} plan",
            },
        )

    workflow_run = WorkflowRun(
        workflow_id=workflow.id,
        user_id=current_user.id,
        input=body.input,
        total_steps=len(workflow.steps),
        engine=engine,
        steps=workflow.steps,
    )
    db.add(workflow_run)
    await db.execute(
        update(Workflow)
        .where(Workflow.id == workflow.id)
        .values(total_runs=Workflow.total_runs + 1)
    )
    await db.commit()
    await db.refresh(workflow_run)

    from app.workers.tasks import run_workflow_task
    await asyncio.to_thread(run_workflow_task.delay, workflow_run.id)

    data = WorkflowRunOut.model_validate(workflow_run).model_dump()
    data["workflow_name"] = workflow.name
    return {"status": "success", "data": data}


@workflows_router.get("/{workflow_id}/runs", summary="List runs for a workflow", response_model=WorkflowRunListResponse)
async def list_workflow_runs(
    workflow_id: str,
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_scope("workflows:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _get_owned_workflow(workflow_id, current_user.id, db)

    base_filter = and_(WorkflowRun.workflow_id == workflow_id, WorkflowRun.user_id == current_user.id)

    query = (
        select(WorkflowRun)
        .where(base_filter)
        .order_by(WorkflowRun.created_at.desc(), WorkflowRun.id.desc())
        .limit(limit + 1)
    )

    if cursor:
        cursor_ts, cursor_id = decode_cursor(cursor)
        query = query.where(
            or_(
                WorkflowRun.created_at < cursor_ts,
                and_(WorkflowRun.created_at == cursor_ts, WorkflowRun.id < cursor_id),
            )
        )

    total = (await db.execute(
        select(func.count()).select_from(WorkflowRun).where(base_filter)
    )).scalar() or 0

    result = await db.execute(query)
    runs = result.scalars().all()

    has_more = len(runs) > limit
    items = runs[:limit]
    next_cursor = encode_cursor(items[-1].created_at, items[-1].id) if has_more and items else None

    return {
        "status": "success",
        "data": [WorkflowRunOut.model_validate(r).model_dump() for r in items],
        "meta": {"next_cursor": next_cursor, "total": total},
    }


@workflow_runs_router.get("/{workflow_run_id}", summary="Get workflow run detail", response_model=WorkflowRunResponse)
async def get_workflow_run(
    workflow_run_id: str,
    current_user: User = Depends(require_scope("workflows:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(WorkflowRun, Workflow.name.label("workflow_name"))
        .outerjoin(Workflow, WorkflowRun.workflow_id == Workflow.id)
        .where(and_(WorkflowRun.id == workflow_run_id, WorkflowRun.user_id == current_user.id))
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WORKFLOW_RUN_NOT_FOUND", "message": "Workflow run not found"},
        )
    wf_run, workflow_name = row
    data = WorkflowRunOut.model_validate(wf_run).model_dump()
    data["workflow_name"] = workflow_name

    # Include child runs
    child_result = await db.execute(
        select(Run, Agent.name.label("agent_name"))
        .outerjoin(Agent, Run.agent_id == Agent.id)
        .where(Run.workflow_run_id == workflow_run_id)
        .order_by(Run.created_at.asc())
    )
    from app.schemas.run import RunOut
    child_runs = []
    for run, agent_name in child_result.all():
        d = RunOut.model_validate(run).model_dump()
        d["agent_name"] = agent_name
        d["workflow_step"] = run.workflow_step
        child_runs.append(d)
    data["child_runs"] = child_runs

    # The steps this run follows: its own copy, or the workflow's for older runs.
    steps = wf_run.steps
    if steps is None:
        steps = (await db.execute(select(Workflow.steps).where(Workflow.id == wf_run.workflow_id))).scalar_one_or_none()
    enriched = await _enrich_steps_with_agent_names(db, [{"steps": [dict(s) for s in steps or []]}])
    data["step_defs"] = enriched[0]["steps"]

    return {"status": "success", "data": data}


# ── WebSocket for workflow run ────────────────────────────────


_DONE_STATUSES = RunStatus.TERMINAL


@workflow_runs_router.websocket("/{workflow_run_id}/ws")
async def workflow_run_ws(
    workflow_run_id: str,
    websocket: WebSocket,
    token: str | None = Query(default=None),
) -> None:
    """Auth via Sec-WebSocket-Protocol `bearer.<JWT>` (what the web app sends)
    or `?token=`, like the run stream."""
    from app.api.v1.runs import _extract_ws_token, _ws_authenticate

    request_id_var.set(f"ws-{token_hex(6)}")
    auth_token = _extract_ws_token(websocket, token)
    if not auth_token:
        await websocket.close(code=4401)
        return
    user_id = await _ws_authenticate(websocket, auth_token)
    if user_id is None:
        return

    async with AsyncSessionFactory() as db:
        user_result = await db.execute(select(User.is_active).where(User.id == user_id))
        is_active = user_result.scalar_one_or_none()
        if not is_active:
            await websocket.close(code=4401)
            return

        result = await db.execute(
            select(WorkflowRun).where(and_(WorkflowRun.id == workflow_run_id, WorkflowRun.user_id == user_id))
        )
        wf_run = result.scalar_one_or_none()
        if not wf_run:
            await websocket.close(code=4404)
            return

        if wf_run.status in _DONE_STATUSES:
            msg = json.dumps({
                "event": "done",
                "data": {"status": wf_run.status, "result": wf_run.result or wf_run.error_message or ""},
            })
            await websocket.send_text(msg)
            await websocket.close()
            return

    ws_active_connections.inc()
    try:
        redis = await get_pubsub_redis()
        # As long as a workflow's task may run (a paused run's page reconnects).
        async with asyncio.timeout(2700):
            async with redis.pubsub() as ps:
                await ps.subscribe(f"workflow_run:{workflow_run_id}")
                try:
                    async for message in ps.listen():
                        if message["type"] != "message":
                            continue
                        # Validate JSON before forwarding to client
                        try:
                            event_payload = json.loads(message["data"])
                        except json.JSONDecodeError:
                            continue
                        await websocket.send_text(message["data"])
                        if event_payload.get("event") == "done":
                            break
                except WebSocketDisconnect:
                    pass
    except TimeoutError:
        await websocket.close(code=1001)
    except Exception:
        logger.exception("workflow_run_ws_error run_id=%s", workflow_run_id)
        await websocket.close(code=1011)
    finally:
        ws_active_connections.dec()


# ── Helpers ───────────────────────────────────────────────────


async def _workflow_response(db: AsyncSession, workflow: Workflow) -> dict:
    """Serialize a single workflow and enrich steps with agent names."""
    data = WorkflowOut.model_validate(workflow).model_dump()
    await _enrich_steps_with_agent_names(db, [data])
    return {"status": "success", "data": data}


async def _enrich_steps_with_agent_names(
    db: AsyncSession, workflows_data: list[dict],
) -> list[dict]:
    """Add agent_name to each step dict (agent steps + parallel branches)."""
    agent_ids: set[str] = set()
    for w in workflows_data:
        for step in w.get("steps", []):
            if aid := step.get("agent_id"):
                agent_ids.add(aid)
            for b in (step.get("branches") or []):
                if bid := b.get("agent_id"):
                    agent_ids.add(bid)
    if not agent_ids:
        return workflows_data

    result = await db.execute(
        select(Agent.id, Agent.name).where(
            Agent.id.in_(agent_ids),
            Agent.is_active == True,  # noqa: E712
        )
    )
    name_map = dict(result.all())

    for w in workflows_data:
        for step in w.get("steps", []):
            st = step.get("step_type", "agent")
            if st == "agent":
                step["agent_name"] = name_map.get(step.get("agent_id", ""), "Unknown Agent")
            elif st == "parallel":
                for b in (step.get("branches") or []):
                    b["agent_name"] = name_map.get(b.get("agent_id", ""), "Unknown Agent")
    return workflows_data


async def _get_owned_workflow(workflow_id: str, user_id: str, db: AsyncSession) -> Workflow:
    result = await db.execute(
        select(Workflow).where(
            and_(Workflow.id == workflow_id, Workflow.user_id == user_id, Workflow.is_active == True)  # noqa: E712
        )
    )
    workflow = result.scalar_one_or_none()
    if not workflow:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WORKFLOW_NOT_FOUND", "message": "Workflow not found"},
        )
    return workflow
