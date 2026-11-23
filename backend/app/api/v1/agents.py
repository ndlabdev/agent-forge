from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, func, null

from app.core.agent_access import Access, accessible_agents, delegable, org_role, step_space
from app.api.deps import get_active_org, get_owned_agent, require_scope
from app.core.database import get_db
from app.models.agent_memory import AgentMemory
from app.models.agent import Agent
from app.models.agent_assignment import AgentAssignment
from app.models.org_member import OrgMember
from app.models.user import User
from app.schemas.pipeline import has_approval_step
from app.core import agent_bundle
from app.core.rate_limit import check_rate_limit
from app.schemas.agent import PIPELINE_PROMPT, AgentCreate, AgentExport, AgentOut, AgentUpdate
from app.schemas.guardrails import ActionsConfig, GuardrailsConfig
from app.schemas.responses import AgentExportResponse, AgentListResponse, AgentResponse
from app.utils.pagination import encode_cursor, decode_cursor
from app.tools.registry import get_active_tool_names
from app.utils.activity import record_activity
from app.utils.query_helpers import escape_like

from app.core.org_scope import Scope


# What a new agent's guardrails are when its creator didn't set any.
_NEW_AGENT_GUARDRAILS = GuardrailsConfig(actions=ActionsConfig(rule_of_two=True))

router = APIRouter()


async def _with_access(db: AsyncSession, user_id: str, agents: list[Agent], data: list[dict]) -> list[dict]:
    """Each agent of a list with your access to it (core/agent_access.access_levels)."""
    from app.core.agent_access import access_levels
    levels = await access_levels(db, user_id, agents)
    for item in data:
        item["access"] = levels.get(item["id"])
    return data


async def _require_org_manager(db: AsyncSession, org_id: str | None, user_id: str, what: str) -> None:
    """For an organization's agent, publishing it to the marketplace or
    exporting it — handing its prompt outside — is its owner's and admins'
    call (docs/ORG_PLAN.md §7.4). A personal agent: its owner's, as before."""
    if not org_id:
        return
    from app.core.agent_access import ORG_MANAGERS, org_role
    if await org_role(db, user_id, org_id) not in ORG_MANAGERS:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "ROLE_REQUIRED", "need": "admin",
            "message": f"Only the organization's owner or an admin can {what}"})


async def _validate_tools(tools: list[str], scope: Scope) -> None:
    """Validate tool names against the active tools a run of this agent may
    use: built-in ones, and the custom / MCP tools of its scope
    (core/org_scope — an organization's agent: the organization's)."""
    active_tools = await get_active_tool_names(scope)
    invalid = [t for t in tools if t not in active_tools]
    if invalid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_TOOLS", "message": f"Unknown or inactive tools: {', '.join(invalid)}"},
        )


def _agent_response(agent: Agent) -> dict:
    return {
        "status": "success",
        "data": AgentOut.model_validate(agent).model_dump(),
    }


# Settings of one agent's own model loop: an agent with steps has none.
_SINGLE_STEP_SETTINGS = {
    "system_prompt", "model_preference", "tools", "max_steps", "max_budget", "approval_config",
    "collaboration_config", "prompt_template_id", "prompt_version_pinned", "prompt_template_values",
    "output_schema", "guardrails", "memory_notes", "memory_people",
}


def _step_agent_gone() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={"code": "STEP_AGENT_UNAVAILABLE",
                "message": "A step names an agent that is no longer available. Fix the steps first."},
    )


async def _agent_response_named(db: AsyncSession, agent: Agent) -> dict:
    response = _agent_response(agent)
    await _name_step_agents(db, [response["data"]])
    return response


async def _name_step_agents(db: AsyncSession, agents_data: list[dict]) -> list[dict]:
    """Add agent_name to the agent steps (and parallel branches) of multi-step
    agents — one query for the whole list."""
    refs = [ref for data in agents_data for step in data.get("pipeline") or []
            for ref in (step, *(step.get("branches") or [])) if ref.get("agent_id")]
    if not refs:
        return agents_data
    multi = [data["id"] for data in agents_data if data.get("pipeline")]
    rows = (await db.execute(
        select(Agent.id, Agent.name, Agent.user_id, Agent.output_schema)
        .where(Agent.id.in_({ref["agent_id"] for ref in refs} | set(multi)))
    )).all()
    owner = {row.id: row.user_id for row in rows}
    names = {(row.id, row.user_id): row.name for row in rows}
    # The fields of an agent's structured answer: what a later step can read one by one.
    fields = {(row.id, row.user_id): sorted(((row.output_schema or {}).get("properties") or {}).keys())[:30]
              for row in rows}
    # A step can only run an agent of the same owner; steps saved before that
    # was enforced may name someone else's — whose name is not this owner's to see.
    for data in agents_data:
        for step in data.get("pipeline") or []:
            for ref in (step, *(step.get("branches") or [])):
                if ref.get("agent_id"):
                    key = (ref["agent_id"], owner.get(data["id"]))
                    ref["agent_name"] = names.get(key, "Unknown agent")
                    ref["output_fields"] = fields.get(key, [])
    return agents_data


async def _step_of(db: AsyncSession, agent: Agent) -> str | None:
    """The name of a multi-step agent one of whose steps runs *agent*, if any."""
    return (await db.execute(
        select(Agent.name).where(
            step_space(agent.user_id, agent.org_id), Agent.is_active.is_(True), Agent.pipeline.is_not(None),
            or_(Agent.pipeline.contains([{"agent_id": agent.id}]),
                Agent.pipeline.contains([{"branches": [{"agent_id": agent.id}]}])),
        ).limit(1)
    )).scalar_one_or_none()


async def _validate_pipeline(
    db: AsyncSession, steps: list[dict], *, owner_id: str, org_id: str | None, editor_id: str,
    agent_id: str | None = None,
) -> None:
    """A step may name only a single-step agent that belongs with this one
    (core/agent_access.step_space: an organization's agent, any of its
    organization's; a personal one, its owner's own), active — and one whoever
    sets the steps may use: nobody puts in a step an agent they can't see.
    (The run checks again — workers/pipeline_runner._steps_allowed — as steps
    can be reached without passing here.) And an agent some other agent's step
    runs can't get steps."""
    wanted = {ref["agent_id"] for step in steps for ref in (step, *(step.get("branches") or []))
              if ref.get("agent_id")}
    if wanted:
        found = (await db.execute(
            select(Agent.name, Agent.approval_config).where(
                Agent.id.in_(wanted), step_space(owner_id, org_id), accessible_agents(editor_id, Access.USE),
                Agent.is_active.is_(True), Agent.pipeline.is_(None),
            )
        )).all()
        if len(found) != len(wanted) or agent_id in wanted:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_STEP_AGENT",
                        "message": ("Each step must use a single-step agent of this organization that you can use"
                                    if org_id else "Each step must use one of your own single-step agents")},
            )
        # A step's run has nobody to ask: an agent that waits for its tools to
        # be approved would hold a worker until the request expires.
        gated = sorted(row.name for row in found if (row.approval_config or {}).get("enabled"))
        if gated:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "STEP_AGENT_NEEDS_APPROVAL",
                        "message": f"“{gated[0]}” asks for approval before it uses its tools, so it can't be a step. "
                                   "Turn that off for it, or put an approval step where a person should decide."},
            )
    if agent_id:
        used_by = (await db.execute(
            select(Agent.name).where(
                step_space(owner_id, org_id), Agent.is_active.is_(True), Agent.pipeline.is_not(None),
                or_(Agent.pipeline.contains([{"agent_id": agent_id}]),
                    Agent.pipeline.contains([{"branches": [{"agent_id": agent_id}]}])),
            ).limit(1)
        )).scalar_one_or_none()
        if used_by:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "AGENT_IS_A_STEP",
                        "message": f"This agent is a step of “{used_by}”, so it can't have steps of its own"},
            )


@router.get("", summary="List agents with cursor pagination", response_model=AgentListResponse)
async def list_agents(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=200),
    model: str | None = Query(default=None),
    tool: str | None = Query(default=None),
    include_total: bool = Query(default=True, description="Set false to skip total count (faster for large datasets)"),
    space: str | None = Query(default=None, max_length=50, description=(
        "Only one space's agents: 'personal', or an organization you are in (its id). "
        "Default: yours and the selected organization's")),
    sort: Literal["newest", "recent", "name", "runs"] = Query(default="newest", description=(
        "newest (created), recent (last run, else created), name, runs (most first)")),
    current_user: User = Depends(require_scope("agents:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Your personal agents, and those of the organization you have selected
    # that you have access to (core/agent_access: owner/admin all of them,
    # anyone else those shared with them) — or one space's.
    if space == "personal":
        in_view = Agent.org_id.is_(None)
    elif space:
        if await org_role(db, current_user.id, space) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "ORG_NOT_FOUND", "message": "Organization not found"})
        in_view = Agent.org_id == space
    else:
        org_data = await get_active_org(current_user, db)
        in_view = or_(Agent.org_id.is_(None), Agent.org_id == org_data[1].id) if org_data else Agent.org_id.is_(None)
    base_filter = and_(Agent.is_active.is_(True), accessible_agents(current_user.id, Access.USE), in_view)

    # Keyset on (key, id) for the time orders; an offset for name and runs.
    used = func.coalesce(Agent.last_run_at, Agent.created_at)
    order = {
        "newest": (Agent.created_at.desc(), Agent.id.desc()),
        "recent": (used.desc(), Agent.id.desc()),
        "name": (func.lower(Agent.name), Agent.id),
        "runs": (Agent.total_runs.desc(), Agent.id),
    }[sort]
    query = select(Agent).where(base_filter).order_by(*order).limit(limit + 1)

    if search:
        pattern = f"%{escape_like(search)}%"
        query = query.where(or_(Agent.name.ilike(pattern), Agent.description.ilike(pattern)))
    if model:
        query = query.where(Agent.model_preference == model)
    if tool:
        active_tools = await get_active_tool_names()
        if tool not in active_tools:
            raise HTTPException(status_code=400, detail={"code": "INVALID_TOOL", "message": f"Unknown tool: {tool}"})
        query = query.where(Agent.tools.contains([tool]))

    offset = 0
    if cursor and sort in ("name", "runs"):
        offset = _decode_offset(cursor)
        query = query.offset(offset)
    elif cursor:
        cursor_ts, cursor_id = decode_cursor(cursor)
        key = Agent.created_at if sort == "newest" else used
        query = query.where(or_(key < cursor_ts, and_(key == cursor_ts, Agent.id < cursor_id)))

    # Total count only when explicitly requested (expensive on large datasets)
    total: int | None = None
    if include_total:
        count_query = select(func.count()).select_from(Agent).where(base_filter)
        if search:
            pattern = f"%{escape_like(search)}%"
            count_query = count_query.where(or_(Agent.name.ilike(pattern), Agent.description.ilike(pattern)))
        if model:
            count_query = count_query.where(Agent.model_preference == model)
        if tool:
            count_query = count_query.where(Agent.tools.contains([tool]))
        total = (await db.execute(count_query)).scalar() or 0

    result = await db.execute(query)
    agents = result.scalars().all()

    has_more = len(agents) > limit
    items = agents[:limit]
    next_cursor = None
    if has_more and items:
        last = items[-1]
        if sort in ("name", "runs"):
            next_cursor = _encode_offset(offset + limit)
        else:
            next_cursor = encode_cursor(last.created_at if sort == "newest" else (last.last_run_at or last.created_at),
                                        last.id)

    data = [AgentOut.model_validate(a).model_dump() for a in items]
    failed = await _recent_failures(db, [a.id for a in items])
    for d in data:
        d["recent_failed"] = failed.get(d["id"], 0)
    return {
        "status": "success",
        "data": await _with_access(db, current_user.id, items, await _name_step_agents(db, data)),
        "meta": {"next_cursor": next_cursor, "total": total},
    }


def _encode_offset(offset: int) -> str:
    import base64
    return base64.b64encode(f"o|{offset}".encode()).decode()


def _decode_offset(cursor: str) -> int:
    import base64
    try:
        raw = base64.b64decode(cursor.encode()).decode()
        kind, value = raw.split("|", 1)
        offset = int(value)
        if kind != "o" or not 0 <= offset <= 100_000:
            raise ValueError
        return offset
    except Exception as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"code": "INVALID_CURSOR", "message": "Invalid cursor"}) from exc


async def _recent_failures(db: AsyncSession, agent_ids: list[str]) -> dict[str, int]:
    """Per agent: runs that failed in the last 7 days (top-level, not evals) —
    one grouped query for a page (idx_runs_agent)."""
    from datetime import datetime, timedelta, timezone

    from app.models.run import Run, RunStatus
    if not agent_ids:
        return {}
    since = datetime.now(timezone.utc) - timedelta(days=7)
    rows = (await db.execute(
        select(Run.agent_id, func.count()).where(
            Run.agent_id.in_(agent_ids), Run.created_at >= since,
            Run.status.in_([RunStatus.ERROR, RunStatus.TIMEOUT]),
            Run.parent_run_id.is_(None), Run.origin.is_distinct_from("eval"))
        .group_by(Run.agent_id))).all()
    return dict(rows)


@router.get("/deleted", summary="Deleted agents you can still restore")
async def list_deleted_agents(
    current_user: User = Depends(require_scope("agents:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The trash (docs/AGENTS_UI_PLAN.md §7): agents deleted in the last 30
    days that you would manage — your own; an organization's, as its owner,
    an admin or one it was shared with to manage."""
    from app.core import agent_trash
    from app.models.agent_schedule import AgentSchedule
    rows = (await db.execute(
        select(Agent, User.name)
        .outerjoin(User, User.id == Agent.deleted_by)
        .where(agent_trash.in_trash(), accessible_agents(current_user.id, Access.MANAGE))
        .order_by(Agent.deleted_at.desc()).limit(100))).all()
    ids = [a.id for a, _ in rows]
    paused = dict((await db.execute(
        select(AgentSchedule.agent_id, func.count()).where(
            AgentSchedule.agent_id.in_(ids), AgentSchedule.paused_reason == agent_trash.PAUSED_DELETED)
        .group_by(AgentSchedule.agent_id))).all()) if ids else {}
    return {"status": "success", "data": [{
        "id": a.id, "name": a.name, "description": a.description, "org_id": a.org_id,
        "steps": len(a.pipeline or []), "model_preference": a.model_preference,
        "deleted_at": a.deleted_at, "deleted_by": "you" if a.deleted_by == current_user.id else by,
        "restorable_until": agent_trash.restorable_until(a.deleted_at),
        "schedules_paused": paused.get(a.id, 0), "total_runs": a.total_runs,
    } for a, by in rows]}


@router.post("/{agent_id}/restore", summary="Restore a deleted agent")
async def restore_agent(
    agent_id: str,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Back as it was: its sharing, knowledge, memory, webhooks and widget
    answer again; the schedules its deletion paused turn back on from their
    next time (no catch-up for the ones missed)."""
    from app.core import agent_trash
    agent = await agent_trash.trashed_agent_for(db, agent_id, current_user.id)
    result = await agent_trash.restore_agent(db, agent_id) if agent is not None else None
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {
            "code": "AGENT_NOT_IN_TRASH",
            "message": "It can't be restored: it isn't in the trash (restored already, or deleted for good)"})
    await record_activity(
        db, org_id=agent.org_id, actor_id=current_user.id, event_type="agent.restored", target_type="agent",
        target_id=agent_id, target_name=agent.name, summary=f"restored agent {agent.name}")
    await db.commit()
    from app.core.widgets import forget_agent_views
    await forget_agent_views(db, agent_id)
    await db.refresh(agent)
    # What it relied on and is gone now: its Prompt Library prompt (its tools
    # say so on the agent's page — GET /tools/status).
    prompt_missing = False
    if agent.prompt_template_id:
        from app.models.prompt_template import PromptTemplate
        prompt_missing = not (await db.execute(select(PromptTemplate.is_active).where(
            PromptTemplate.id == agent.prompt_template_id))).scalar_one_or_none()
    response = await _agent_response_named(db, agent)
    response["data"]["restored"] = {**result, "prompt_missing": prompt_missing}
    return response


@router.post("/{agent_id}/duplicate", status_code=status.HTTP_201_CREATED, summary="Make a copy of an agent",
             response_model=AgentResponse)
async def duplicate_agent(
    agent_id: str,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """A new agent with its settings (docs/AGENTS_UI_PLAN.md Q2): instructions
    (or its Prompt Library link), model, tools, knowledge bases, limits,
    output schema, guardrails, approvals, collaboration, steps — in the same
    space. Not its memory, runs, schedules, webhooks, widget, sharing or
    Connect settings: those belong to the agent they were made for."""
    from app.models.agent_knowledge_base import AgentKnowledgeBase
    src = await get_owned_agent(agent_id, current_user.id, db, need=Access.MANAGE)
    await check_rate_limit(f"rl:agent_duplicate:{current_user.id}", limit=30, window_seconds=3600)
    copy = Agent(
        user_id=current_user.id, org_id=src.org_id,
        name=f"{src.name} (copy)"[:200], description=src.description,
        system_prompt=src.system_prompt, prompt_template_id=src.prompt_template_id,
        prompt_version_pinned=src.prompt_version_pinned, prompt_template_values=src.prompt_template_values,
        model_preference=src.model_preference, tools=list(src.tools or []),
        approval_config=src.approval_config, collaboration_config=src.collaboration_config,
        memory_notes=src.memory_notes, memory_people=src.memory_people,
        output_schema=src.output_schema, guardrails=src.guardrails,
        pipeline=src.pipeline or null(), max_steps=src.max_steps, max_budget=src.max_budget, is_public=False,
    )
    db.add(copy)
    await db.flush()
    kb_ids = (await db.execute(select(AgentKnowledgeBase.kb_id).where(
        AgentKnowledgeBase.agent_id == src.id))).scalars().all()
    for kb_id in kb_ids:
        db.add(AgentKnowledgeBase(agent_id=copy.id, kb_id=kb_id))
    if src.org_id and await org_role(db, current_user.id, src.org_id) == "member":
        # Its maker manages it — as a share an admin can take back (as for a new agent).
        db.add(AgentAssignment(org_id=src.org_id, agent_id=copy.id, user_id=current_user.id, level="manage"))
    await record_activity(
        db, org_id=copy.org_id, actor_id=current_user.id, event_type="agent.created", target_type="agent",
        target_id=copy.id, target_name=copy.name, summary=f"duplicated agent {src.name} as {copy.name}",
        metadata={"via": "duplicate", "from": src.name})
    await db.commit()
    await db.refresh(copy)
    return await _agent_response_named(db, copy)


@router.get("/{agent_id}/overview", summary="What an agent has, how it's doing, and what deleting it stops")
async def agent_overview(
    agent_id: str,
    current_user: User = Depends(require_scope("agents:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """For its managers (docs/AGENTS_UI_PLAN.md Q1, §7): its instructions,
    knowledge, schedules, webhooks, widget, sharing, Gallery listing and the
    agents that run it as a step — everyone's, since deleting it stops them
    all — and its last 7 days of runs and latest eval."""
    from datetime import datetime, timedelta, timezone

    from app.models.agent_knowledge_base import AgentKnowledgeBase
    from app.models.agent_schedule import AgentSchedule
    from app.models.agent_webhook import AgentWebhook
    from app.models.agent_widget import AgentWidget
    from app.models.eval import EvalRun, EvalSuite
    from app.models.knowledge_base import KnowledgeBase
    from app.models.listing import Listing, ListingStatus
    from app.models.run import Run, RunStatus
    agent = await get_owned_agent(agent_id, current_user.id, db, need=Access.MANAGE)

    async def count(q) -> int:
        return (await db.execute(q)).scalar_one()
    schedules_active = await count(select(func.count()).select_from(AgentSchedule).where(
        AgentSchedule.agent_id == agent_id, AgentSchedule.is_active.is_(True)))
    schedules_paused = await count(select(func.count()).select_from(AgentSchedule).where(
        AgentSchedule.agent_id == agent_id, AgentSchedule.is_active.is_(False)))
    webhooks = await count(select(func.count()).select_from(AgentWebhook).where(
        AgentWebhook.agent_id == agent_id, AgentWebhook.is_active.is_(True)))
    widget_on = await count(select(func.count()).select_from(AgentWidget).where(
        AgentWidget.agent_id == agent_id, AgentWidget.is_active.is_(True))) > 0
    kbs = await count(select(func.count()).select_from(AgentKnowledgeBase)
                      .join(KnowledgeBase, KnowledgeBase.id == AgentKnowledgeBase.kb_id)
                      .where(AgentKnowledgeBase.agent_id == agent_id, KnowledgeBase.is_active.is_(True)))
    members = await count(select(func.count()).select_from(AgentAssignment).where(
        AgentAssignment.agent_id == agent_id)) if agent.org_id else 0
    published = await count(select(func.count()).select_from(Listing).where(
        Listing.source_agent_id == agent_id, Listing.status == ListingStatus.PUBLISHED)) > 0
    step_of = list((await db.execute(select(Agent.id, Agent.name).where(
        step_space(agent.user_id, agent.org_id), Agent.is_active.is_(True), Agent.pipeline.is_not(None),
        Agent.id != agent_id,
        or_(Agent.pipeline.contains([{"agent_id": agent_id}]),
            Agent.pipeline.contains([{"branches": [{"agent_id": agent_id}]}])),
        accessible_agents(current_user.id, Access.USE)).limit(5))).all())

    since = datetime.now(timezone.utc) - timedelta(days=7)
    mine = and_(Run.agent_id == agent_id, Run.parent_run_id.is_(None), Run.origin.is_distinct_from("eval"))
    week = (await db.execute(select(Run.status, func.count()).where(mine, Run.created_at >= since)
                             .group_by(Run.status))).all()
    errors = (await db.execute(select(Run.id, Run.created_at, Run.error_message).where(
        mine, Run.status.in_([RunStatus.ERROR, RunStatus.TIMEOUT])).order_by(Run.created_at.desc()).limit(3))).all()
    last_eval = (await db.execute(
        select(EvalRun.status, EvalRun.passed, EvalRun.failed, EvalRun.total_cases, EvalRun.created_at, EvalSuite.name)
        .join(EvalSuite, EvalSuite.id == EvalRun.suite_id)
        .where(EvalRun.agent_id == agent_id, EvalRun.draft.is_(None))
        .order_by(EvalRun.created_at.desc()).limit(1))).one_or_none()
    prompt = None
    if agent.prompt_template_id:
        from app.models.prompt_template import PromptTemplate
        row = (await db.execute(select(PromptTemplate.name, PromptTemplate.is_active).where(
            PromptTemplate.id == agent.prompt_template_id))).one_or_none()
        prompt = {"id": agent.prompt_template_id, "name": row.name if row and row.is_active else None,
                  "missing": not (row and row.is_active)}
    by_status = dict(week)
    return {"status": "success", "data": {
        "instructions": {"from_library": prompt},
        "model_preference": agent.model_preference, "tools": len(agent.tools or []),
        "steps": len(agent.pipeline or []), "knowledge_bases": kbs,
        "schedules": {"active": schedules_active, "paused": schedules_paused},
        "webhooks": webhooks, "widget_on": widget_on, "members": members, "published": published,
        "step_of": [{"id": i, "name": n} for i, n in step_of],
        "runs_7d": {"total": sum(by_status.values()),
                    "failed": by_status.get(RunStatus.ERROR, 0) + by_status.get(RunStatus.TIMEOUT, 0)},
        "last_run_at": agent.last_run_at,
        "recent_errors": [{"run_id": r.id, "at": r.created_at, "message": (r.error_message or "")[:200]} for r in errors],
        "last_eval": {"suite": last_eval.name, "status": last_eval.status, "passed": last_eval.passed,
                      "failed": last_eval.failed, "total": last_eval.total_cases, "at": last_eval.created_at}
        if last_eval else None,
    }}


# The Quality block's window and how much of each list it shows.
QUALITY_MONTHS = 12
QUALITY_VERSIONS = 6
QUALITY_DOWN_RATED = 5


@router.get("/{agent_id}/quality", summary="How good its answers are: its tests by version, and real use by month")
async def agent_quality(
    agent_id: str,
    current_user: User = Depends(require_scope("agents:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The agent's Overview › Quality (docs/features/evals.md §8): its own
    runs (not evals, not steps of another agent) by month — finished,
    failed, rated up and down — when each version was saved, the latest
    result of each suite on each recent version, and the answers rated down."""
    from datetime import datetime, timedelta, timezone

    from app.models.agent_version import AgentVersion
    from app.models.eval import EvalRun, EvalStatus, EvalSuite
    from app.models.run import Run, RunStatus
    agent = await get_owned_agent(agent_id, current_user.id, db, need=Access.MANAGE)
    since = (datetime.now(timezone.utc) - timedelta(days=31 * QUALITY_MONTHS)).replace(
        day=1, hour=0, minute=0, second=0, microsecond=0)
    mine = and_(Run.agent_id == agent_id, Run.parent_run_id.is_(None), Run.origin.is_distinct_from("eval"))
    month = func.date_trunc("month", Run.created_at)
    failed = Run.status.in_([RunStatus.ERROR, RunStatus.TIMEOUT])
    by_month = (await db.execute(
        select(month.label("m"), func.count(),
               func.count().filter(Run.status == RunStatus.SUCCESS), func.count().filter(failed),
               func.count().filter(Run.rating > 0), func.count().filter(Run.rating < 0))
        .where(mine, Run.created_at >= since).group_by(month).order_by(month))).all()
    totals = (await db.execute(select(
        func.count(), func.count().filter(Run.status == RunStatus.SUCCESS), func.count().filter(failed),
        func.count().filter(Run.rating > 0), func.count().filter(Run.rating < 0),
        func.count().filter(Run.rating > 0, Run.status == RunStatus.SUCCESS, Run.user_id == current_user.id),
    ).where(mine))).one()
    # A version row keeps the settings a save replaced: version N+1 began then.
    saved = (await db.execute(select(AgentVersion.version, AgentVersion.created_at).where(
        AgentVersion.agent_id == agent_id, AgentVersion.created_at >= since)
        .order_by(AgentVersion.created_at))).all()
    down = (await db.execute(select(Run.id, Run.task, Run.created_at).where(mine, Run.rating < 0)
                             .order_by(Run.created_at.desc()).limit(QUALITY_DOWN_RATED))).all()
    evals = (await db.execute(
        select(EvalRun.id, EvalRun.suite_id, EvalSuite.name, EvalRun.agent_version, EvalRun.passed,
               EvalRun.total_cases, EvalRun.repeats, EvalRun.flaky, EvalRun.status, EvalRun.created_at)
        .join(EvalSuite, EvalSuite.id == EvalRun.suite_id)
        .where(EvalRun.agent_id == agent_id, EvalRun.draft.is_(None),
               EvalRun.status.in_([EvalStatus.COMPLETED, EvalStatus.PARTIAL]))
        .order_by(EvalRun.created_at.desc()).limit(200))).all()
    # The latest result of each suite on each version, newest versions first.
    suites: dict[str, dict] = {}
    for e in evals:
        suite = suites.setdefault(e.suite_id, {"suite_id": e.suite_id, "name": e.name, "versions": {}})
        version = e.agent_version
        if version in suite["versions"] or len(suite["versions"]) >= QUALITY_VERSIONS:
            continue
        cases = round((e.total_cases or 0) / (e.repeats or 1))
        suite["versions"][version] = {"version": version, "passed": e.passed or 0, "total": cases,
                                      "flaky": e.flaky or 0, "eval_run_id": e.id, "at": e.created_at}
    tests = [{**v, "versions": sorted(v["versions"].values(), key=lambda x: (x["version"] is None, x["version"] or 0))}
             for v in suites.values()]
    # Suites it has that haven't a result yet (made, not run).
    not_run = (await db.execute(select(EvalSuite.name).where(
        EvalSuite.agent_id == agent_id, EvalSuite.id.not_in(list(suites) or [""]))
        .order_by(EvalSuite.created_at.desc()).limit(5))).scalars().all()
    return {"status": "success", "data": {
        "version": agent.version,
        "months": [{"month": m.m.date().isoformat()[:7], "runs": m[1], "finished": m[2], "failed": m[3],
                    "rated_up": m[4], "rated_down": m[5]} for m in by_month],
        "versions_saved": [{"version": v.version + 1, "at": v.created_at} for v in saved],
        "totals": {"runs": totals[0], "finished": totals[1], "failed": totals[2],
                   "rated_up": totals[3], "rated_down": totals[4]},
        # Answers you rated up that "Make tests from its good answers" would use.
        "good_answers": totals[5],
        "rated_down": [{"run_id": r.id, "task": (r.task or "")[:160], "at": r.created_at} for r in down],
        "tests": tests,
        "suites_not_run": list(not_run),
    }}


@router.get("/{agent_id}/risk-profile", summary="Which of the rule of two's three an agent has, and through what")
async def agent_risk_profile(
    agent_id: str,
    current_user: User = Depends(require_scope("agents:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """docs/GUARDRAILS_PLAN.md G2: whether the agent reads content someone
    else wrote, reaches private data, and acts or sends data out — by its
    tools, knowledge, memory, widget and sub-agents. All three: with the
    rule of two on, each action after outside content needs a person."""
    from app.core import guardrails
    from app.models.agent_knowledge_base import AgentKnowledgeBase
    from app.models.agent_widget import AgentWidget
    from app.models.knowledge_base import KnowledgeBase
    agent = await get_owned_agent(agent_id, current_user.id, db, need=Access.MANAGE)
    kbs = (await db.execute(select(func.count()).select_from(AgentKnowledgeBase)
                            .join(KnowledgeBase, KnowledgeBase.id == AgentKnowledgeBase.kb_id)
                            .where(AgentKnowledgeBase.agent_id == agent_id, KnowledgeBase.is_active.is_(True)))
           ).scalar_one()
    widget_on = (await db.execute(select(func.count()).select_from(AgentWidget).where(
        AgentWidget.agent_id == agent_id, AgentWidget.is_active.is_(True)))).scalar_one() > 0
    names = list(agent.tools or [])
    if (agent.collaboration_config or {}).get("enabled"):
        names.append("delegate_to_agent")
    private = [*(["knowledge base"] if kbs else []),
               *(["memory"] if agent.memory_notes or agent.memory_people else [])]
    profile = guardrails.risk_profile(names, private)
    if widget_on:
        profile[guardrails.READS_OUTSIDE].insert(0, "website visitors")
    config = guardrails.normalize(agent.guardrails)
    org_floor = None
    if agent.org_id:
        from app.models.organization import Organization
        org_floor = (await db.execute(select(Organization.guardrails_floor).where(
            Organization.id == agent.org_id))).scalar_one_or_none()
    return {"status": "success", "data": {
        **profile,
        # Its organization's minimum: runs keep at least this, whatever is set here.
        "org_floor": guardrails.normalize(org_floor) if org_floor else None,
        "all_three": all(profile[k] for k in (guardrails.READS_OUTSIDE, guardrails.PRIVATE_DATA, guardrails.ACTS)),
        "rule_of_two": bool(config["actions"]["rule_of_two"]),
    }}


@router.post("/{agent_id}/purge", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a deleted agent for good")
async def purge_agent(
    agent_id: str,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> None:
    """"Delete now" from the trash: its memory goes at once; it can't be restored."""
    from app.core import agent_trash
    agent = await agent_trash.trashed_agent_for(db, agent_id, current_user.id)
    if agent is None or not await agent_trash.purge_now(db, agent_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, {
            "code": "AGENT_NOT_IN_TRASH", "message": "It isn't in the trash"})
    await record_activity(
        db, org_id=agent.org_id, actor_id=current_user.id, event_type="agent.purged", target_type="agent",
        target_id=agent_id, target_name=agent.name, summary=f"deleted agent {agent.name} for good")
    await db.commit()


async def new_agent_org(db: AsyncSession, user: User, org_agent: bool) -> tuple[str | None, OrgMember | None]:
    """Where a new agent goes: (its organization's id, the maker's membership),
    or (None, None) for a personal one."""
    if not org_agent:
        return None, None
    org_data = await get_active_org(user, db)
    if not org_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NOT_IN_ORG", "message": "You are not in an organization"},
        )
    member, org = org_data
    # A viewer only uses agents shared with them (docs/ORG_PLAN.md §7.2).
    if member.role == "viewer":
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "ROLE_REQUIRED", "need": "member",
            "message": "Viewers can't make the organization's agents — ask an owner or admin for the member role"})
    return org.id, member


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a new agent", response_model=AgentResponse)
async def create_agent(
    body: AgentCreate,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    org_id, member = await new_agent_org(db, current_user, body.org_agent)

    # Validate tools against what a run of this agent may use
    if body.tools:
        await _validate_tools(body.tools, Scope(current_user.id, org_id))

    pipeline = [step.model_dump(exclude_none=True) for step in body.pipeline] if body.pipeline else None
    if pipeline:
        await _validate_pipeline(db, pipeline, owner_id=current_user.id, org_id=org_id, editor_id=current_user.id)

    agent = Agent(
        user_id=current_user.id,
        org_id=org_id,
        # SQL NULL, not a JSON null: "has no steps" is tested with IS NULL.
        pipeline=pipeline or null(),
        name=body.name,
        description=body.description,
        system_prompt=body.system_prompt,
        model_preference=body.model_preference,
        tools=body.tools,
        max_steps=body.max_steps,
        max_budget=body.max_budget,
        # Publishing is closed until community listings (docs/MARKETPLACE_PLAN.md MK4): always private.
        is_public=False,
        output_schema=body.output_schema,
        # A new agent starts with the rule of two on (docs/GUARDRAILS_PLAN.md Q2).
        guardrails=(body.guardrails or _NEW_AGENT_GUARDRAILS).model_dump(),
    )
    # Its MCP tools, and custom tools that change things, ask before running.
    asking = await _tools_asking(db, body.tools or [], current_user.id, org_id)
    if asking and not pipeline:
        agent.approval_config = _with_asking(None, asking)
    db.add(agent)
    if org_id and member is not None and member.role == "member":
        # Its maker manages it — as a share an admin can take back (core/agent_access).
        await db.flush()
        db.add(AgentAssignment(org_id=org_id, agent_id=agent.id, user_id=current_user.id, level="manage"))
    await db.flush()
    await record_activity(
        db, org_id=agent.org_id, actor_id=current_user.id,
        event_type="agent.created", target_type="agent",
        target_id=agent.id, target_name=agent.name,
        summary=f"created agent {agent.name}",
    )
    await db.commit()
    await db.refresh(agent)

    return await _agent_response_named(db, agent)


class _StepsEstimate(AgentCreate):
    """The steps as they stand in the editor (a name isn't needed to price them)."""
    name: str = "estimate"


async def _tools_asking(db: AsyncSession, names: list[str], owner_id: str, org_id: str | None) -> list[str]:
    """Of *names*, the tools that ask before running when added to an agent
    of this space: MCP tools unless marked read-only (docs/MCP_SERVERS_PLAN.md
    Q3), custom tools set to ask — by default those that aren't a GET
    (docs/CUSTOM_TOOLS_PLAN.md Q2)."""
    from app.models.custom_tool import CustomTool
    from app.models.mcp_server import McpServerTool
    from app.tools.mcp.naming import is_mcp_name
    mcp = [n for n in names if is_mcp_name(n)]
    custom = [n for n in names if not is_mcp_name(n)]
    asking: set[str] = set()
    if mcp:
        asking |= set((await db.execute(select(McpServerTool.call_name).where(
            McpServerTool.call_name.in_(mcp), McpServerTool.ask_before.is_(True)))).scalars())
    if custom:
        space = CustomTool.org_id == org_id if org_id else and_(CustomTool.user_id == owner_id,
                                                                CustomTool.org_id.is_(None))
        asking |= set((await db.execute(select(CustomTool.name).where(
            CustomTool.name.in_(custom), CustomTool.is_active.is_(True), CustomTool.ask_before.is_(True),
            space))).scalars())
    return [n for n in names if n in asking]


def _with_asking(config: dict | None, tools: list[str]) -> dict:
    """*config* (an agent's approval settings) also asking before *tools*."""
    config = dict(config or {})
    kept = list(dict.fromkeys([*(config.get("tools") or []), *tools]))
    return {**config, "enabled": True, "tools": kept[:50], "timeout_seconds": config.get("timeout_seconds") or 3600}


def _settle_approval(agent: Agent) -> None:
    """Approval is asked only for tools the agent still has; with none left it is off."""
    config = agent.approval_config
    if not config:
        return
    kept = [name for name in config.get("tools") or [] if name in (agent.tools or [])]
    if kept != (config.get("tools") or []) or (config.get("enabled") and not kept):
        agent.approval_config = {**config, "tools": kept, "enabled": bool(config.get("enabled")) and bool(kept)}


@router.post("/steps/estimate", summary="Credits one run of these steps is expected to use")
async def estimate_steps(
    body: _StepsEstimate,
    current_user: User = Depends(require_scope("agents:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """What a run of these steps would cost — before they are saved. Steps
    whose condition isn't met don't run, so this is the most one pass costs."""
    from app.core import run_cost
    from app.core.llm_router import get_models
    steps = [step.model_dump(exclude_none=True) for step in body.pipeline or []]
    org_data = await get_active_org(current_user, db) if body.org_agent else None
    org = org_data[1] if org_data else None
    await _validate_pipeline(db, steps, owner_id=current_user.id, org_id=org.id if org else None,
                             editor_id=current_user.id)
    credits = await run_cost.steps_credits(
        db, steps, owner_id=current_user.id, org_id=org.id if org else None, user_id=current_user.id,
        tier=org.tier if org else current_user.tier, sample_task="", db_models=await get_models(db))
    return {"status": "success", "data": {"credits": credits}}


@router.get("/team-map", summary="How the agents in view fit together")
async def team_map(
    current_user: User = Depends(require_scope("agents:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The Agents page's Team map: the agents in view (yours and the selected
    organization's you may use, as in the list) — which may delegate to which
    (decided at run time) and which run fixed steps; agents with the same
    steps grouped. Collaborators and steps out of view aren't shown."""
    org_data = await get_active_org(current_user, db)
    in_view = or_(Agent.org_id.is_(None), Agent.org_id == org_data[1].id) if org_data else Agent.org_id.is_(None)
    rows = (await db.execute(
        select(Agent.id, Agent.name, Agent.collaboration_config, Agent.pipeline)
        .where(Agent.is_active.is_(True), accessible_agents(current_user.id, Access.USE), in_view)
        .order_by(Agent.name)
    )).all()
    names = {r.id: r.name for r in rows}

    def ref(agent_id: str | None) -> dict | None:
        return {"id": agent_id, "name": names[agent_id]} if agent_id in names else None

    delegates, chains, multi_ids = [], {}, set()
    for r in rows:
        cc = r.collaboration_config or {}
        if cc.get("enabled"):
            collaborators = [c for c in (ref(i) for i in cc.get("allowed_agent_ids") or []) if c]
            if collaborators:
                delegates.append({"id": r.id, "name": r.name, "collaborators": collaborators})
        if r.pipeline:
            multi_ids.add(r.id)
            steps = []
            for step in r.pipeline:
                kind = step.get("step_type", "agent")
                agents = ([ref(step.get("agent_id"))] if kind == "agent"
                          else [ref(b.get("agent_id")) for b in step.get("branches") or []] if kind == "parallel" else [])
                steps.append({"step_number": step.get("step_number"), "type": kind,
                              "agents": [a for a in agents if a]})
            key = repr([(s["type"], [a["id"] for a in s["agents"]]) for s in steps])
            chains.setdefault(key, {"steps": steps, "agents": []})["agents"].append({"id": r.id, "name": r.name})
    delegate_ids = {d["id"] for d in delegates}
    return {
        "status": "success",
        "data": {
            "counts": {
                "total": len(rows),
                "delegates": len(delegates),
                "multi_step": len(multi_ids),
                "single": len([r for r in rows if r.id not in delegate_ids and r.id not in multi_ids]),
            },
            "delegates": delegates,
            "multi_step": sorted(chains.values(), key=lambda c: (-len(c["agents"]), c["agents"][0]["name"])),
        },
    }


@router.get("/{agent_id}", summary="Get agent by ID", response_model=AgentResponse)
async def get_agent(
    agent_id: str,
    current_user: User = Depends(require_scope("agents:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        agent = await get_owned_agent(agent_id, current_user.id, db, need=Access.USE)
    except HTTPException as exc:
        # In the trash and yours to restore: 410 says when, by whom, until when.
        from app.core import agent_trash
        gone = await agent_trash.trashed_agent_for(db, agent_id, current_user.id) if exc.status_code == 404 else None
        if gone is None:
            raise
        by = None
        if gone.deleted_by and gone.deleted_by != current_user.id:
            by = (await db.execute(select(User.name).where(User.id == gone.deleted_by))).scalar_one_or_none()
        raise HTTPException(status.HTTP_410_GONE, {
            "code": "AGENT_DELETED", "message": "This agent was deleted — it can be restored",
            "name": gone.name, "deleted_at": gone.deleted_at.isoformat(),
            "deleted_by": "you" if gone.deleted_by == current_user.id else by,
            "restorable_until": agent_trash.restorable_until(gone.deleted_at).isoformat()}) from exc
    response = await _agent_response_named(db, agent)
    # What its Pro tabs go by — the same plan the server checks them against.
    from app.core.agent_access import LEVELS, access_detail, plan_of
    data = response["data"]
    data["plan"] = await plan_of(db, agent, current_user)
    # Your access and where it comes from — the app says it (docs/ORG_PLAN.md §7.5).
    detail = await access_detail(db, current_user.id, agent)
    data.update(access=detail["access"], access_via=detail["via"], access_role=detail["role"],
                shared_by=detail["shared_by"], shared_at=detail["shared_at"])
    if LEVELS.get(detail["access"], Access.NONE) < Access.MANAGE:
        # Someone who may use it sees what it is and does, not how it is made:
        # its prompt and settings are the organization's (docs/ORG_PLAN.md §7.4).
        data.update(system_prompt="", prompt_template_values=None, guardrails=None, collaboration_config=None)
    return response


@router.put("/{agent_id}", summary="Update an agent", response_model=AgentResponse)
async def update_agent(
    agent_id: str,
    body: AgentUpdate,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_owned_agent(agent_id, current_user.id, db)
    if "is_public" in body.model_fields_set and body.is_public != agent.is_public:
        if body.is_public:
            # The old public marketplace is gone; the Gallery takes community listings later (MK4).
            raise HTTPException(status.HTTP_400_BAD_REQUEST, {
                "code": "PUBLISHING_CLOSED",
                "message": "Publishing agents isn't open yet — the Gallery has Heedpilot's own listings for now"})
        await _require_org_manager(db, agent.org_id, current_user.id, "take its agents off the old marketplace")

    if agent.pipeline and _SINGLE_STEP_SETTINGS & body.model_fields_set:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NOT_FOR_MULTI_STEP_AGENT",
                    "message": "An agent with steps has no prompt, model or tools of its own — set them on the agents its steps run"},
        )

    # Tools it gets must be ones a run of it may use. Those it already has
    # stay even when they no longer work (a server deleted, a tool dropped):
    # the editor shows them unavailable to remove, and runs leave them out
    # (tools/registry) — they don't block saving anything else.
    if body.tools is not None:
        had = set(agent.tools or [])
        await _validate_tools([t for t in body.tools if t not in had], Scope(current_user.id, agent.org_id))

    # A Prompt Library prompt its runs can use: one the editor sees, of the
    # agent's scope, a released version, values that fill it in — checked
    # when any of the three changes (a run would stop otherwise).
    link_fields = {"prompt_template_id", "prompt_version_pinned", "prompt_template_values"}
    if link_fields & body.model_fields_set:
        def _after(field: str):
            return getattr(body, field) if field in body.model_fields_set else getattr(agent, field)
        template_id = _after("prompt_template_id")
        if template_id:
            from app.api.v1.prompt_templates import check_agent_link
            await check_agent_link(db, current_user, agent, template_id,
                                   _after("prompt_version_pinned"), _after("prompt_template_values"))

    # Validate collaboration targets — a coordinator may only delegate to agents
    # the caller can access, never itself, and (L1) never to an approval-gated
    # agent (a delegated run can't pause for a human without hanging the parent).
    if body.collaboration_config is not None and body.collaboration_config.enabled:
        cfg = body.collaboration_config
        if agent_id in cfg.allowed_agent_ids:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"code": "COLLAB_SELF", "message": "An agent cannot delegate to itself"},
            )
        # Like a step's (core/agent_access.step_space): an agent of its own space
        # — an organization's agent, its organization's; a personal one, its
        # owner's own — that whoever sets it may use. Never across spaces: a
        # person's agents (their tools, secrets, knowledge) don't work inside
        # an organization's flow, nor its credits pay for a personal one.
        rows = (
            await db.execute(
                select(Agent.id, Agent.approval_config, Agent.pipeline).where(
                    Agent.id.in_(cfg.allowed_agent_ids),
                    Agent.is_active.is_(True),
                    delegable(agent.user_id, agent.org_id, current_user.id),
                )
            )
        ).all()
        # An agent with an approval step waits for a person just the same.
        found = {r.id: {"enabled": True} if has_approval_step(r.pipeline) else r.approval_config for r in rows}
        missing = [aid for aid in cfg.allowed_agent_ids if aid not in found]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "COLLAB_AGENT_NOT_FOUND",
                    "message": f"Sub-agent(s) not accessible: {', '.join(missing)}",
                },
            )
        approval_blocked = [aid for aid, ac in found.items() if ac and ac.get("enabled")]
        if approval_blocked:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "COLLAB_APPROVAL_UNSUPPORTED",
                    "message": (
                        "Sub-agent(s) have human approval enabled, which is not supported "
                        f"in delegation yet: {', '.join(approval_blocked)}"
                    ),
                },
            )

    if body.approval_config is not None and body.approval_config.enabled and not agent.pipeline:
        step_of = await _step_of(db, agent)
        if step_of:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "AGENT_IS_A_STEP",
                        "message": f"This agent is a step of “{step_of}”, where nobody can approve its tools. "
                                   "Put an approval step in that agent instead."},
            )

    updates = body.model_dump(exclude_unset=True)
    if "pipeline" in updates:
        # An agent keeps the kind it was created as: steps can be replaced, not added or removed.
        if not agent.pipeline or not body.pipeline:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "AGENT_KIND_FIXED",
                        "message": "Steps can only be edited on an agent that was created with steps"},
            )
        updates["pipeline"] = [step.model_dump(exclude_none=True) for step in body.pipeline]
        await _validate_pipeline(db, updates["pipeline"], owner_id=agent.user_id, org_id=agent.org_id,
                                 editor_id=current_user.id, agent_id=agent.id)
    if body.guardrails is not None:
        updates["guardrails"] = body.guardrails.model_dump()  # whole config, defaults filled in
    # An MCP tool added to it asks before running (docs/MCP_SERVERS_PLAN.md
    # Q3) — unless this save sets the approvals itself, or the agent is a
    # step (nobody could approve there).
    if "tools" in updates and "approval_config" not in updates and not agent.pipeline:
        added = [n for n in updates["tools"] or [] if n not in (agent.tools or [])]
        asking = await _tools_asking(db, added, agent.user_id, agent.org_id)
        if asking and not await _step_of(db, agent):
            updates["approval_config"] = _with_asking(agent.approval_config, asking)
    # Keep what the agent was — only when something it keeps really changes
    # (a form saved as it was makes no version).
    from app.core import agent_history
    await agent_history.lock(db, agent)
    kept_changes = sorted(agent_history.changed(agent, updates))
    if kept_changes:
        await agent_history.keep_current(db, agent)

    for field, value in updates.items():
        setattr(agent, field, value)
    if "tools" in updates or "approval_config" in updates:
        _settle_approval(agent)

    # Memory settings decide what is kept about people: who turned them on, and when.
    memory_changes = {k: updates[k] for k in ("memory_notes", "memory_people") if k in updates}
    if memory_changes:
        from app.utils.audit import record_audit
        await record_audit(db, current_user.id, "agent_memory_settings_updated",
                           details=f"agent={agent.id} " + " ".join(f"{k}={v}" for k, v in memory_changes.items()))

    # Safety settings are security events (who turned a guardrail off, and when).
    if "guardrails" in updates:
        from app.utils.audit import record_audit
        g = updates["guardrails"] or {}
        summary = (f"pii_in={g.get('pii', {}).get('input')} pii_out={g.get('pii', {}).get('output')} "
                   f"injection={g.get('injection', {}).get('mode')} terms={g.get('blocked_terms', {}).get('mode')} "
                   f"rule_of_two={(g.get('actions') or {}).get('rule_of_two')} "
                   f"email_to={len((g.get('actions') or {}).get('email_to') or [])} "
                   f"web_hosts={len((g.get('actions') or {}).get('web_hosts') or [])}"
                   if g else "off")
        await record_audit(db, current_user.id, "agent_guardrails_updated", details=f"agent={agent.id} {summary}")

    # A save that changed nothing it keeps (the form saved as it was) isn't a change.
    if kept_changes:
        await record_activity(
            db, org_id=agent.org_id, actor_id=current_user.id,
            event_type="agent.updated", target_type="agent",
            target_id=agent.id, target_name=agent.name,
            summary=f"saved agent {agent.name} as version {agent.version}",
            metadata={"version": agent.version, "changed": kept_changes},
        )
    await db.commit()
    await db.refresh(agent)
    if "name" in updates:
        from app.core.widgets import forget_agent_views
        await forget_agent_views(db, agent.id)

    return await _agent_response_named(db, agent)


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete an agent (soft delete)")
async def delete_agent(
    agent_id: str,
    now: bool = Query(False, description=(
        "Delete it for good now: its memory goes at once and it can't be restored. "
        "Otherwise it can be restored for 30 days (docs/AGENTS_UI_PLAN.md §7)")),
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> None:
    agent = await get_owned_agent(agent_id, current_user.id, db)

    # A step of an agent with steps: that agent's runs would stop working.
    used_by = (await db.execute(
        select(Agent.name).where(
            step_space(agent.user_id, agent.org_id), Agent.is_active.is_(True), Agent.pipeline.is_not(None),
            Agent.id != agent_id,
            or_(Agent.pipeline.contains([{"agent_id": agent_id}]),
                Agent.pipeline.contains([{"branches": [{"agent_id": agent_id}]}])),
        ).limit(3)
    )).scalars().all()
    if used_by:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "AGENT_IS_A_STEP",
                    "message": f"This agent is a step of: {', '.join(used_by)}. Remove it from their steps first."},
        )

    agent_name = agent.name
    agent_org_id = agent.org_id
    # Into the trash: its schedules pause, its memory is kept for 30 days — or
    # purged now (core/agent_trash).
    from app.core import agent_trash
    await agent_trash.delete_agent(db, agent, current_user.id, now=now)
    await record_activity(
        db, org_id=agent_org_id, actor_id=current_user.id,
        event_type="agent.purged" if now else "agent.trashed", target_type="agent",
        target_id=agent_id, target_name=agent_name,
        summary=f"deleted agent {agent_name} for good" if now else f"moved agent {agent_name} to the trash",
    )
    await db.commit()
    from app.core.widgets import forget_agent_views
    await forget_agent_views(db, agent_id)


@router.get("/{agent_id}/export", summary="Export agent configuration as portable JSON", response_model=AgentExportResponse)
async def export_agent(
    agent_id: str,
    current_user: User = Depends(require_scope("agents:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_owned_agent(agent_id, current_user.id, db)
    await _require_org_manager(db, agent.org_id, current_user.id, "export its agents")
    if agent.pipeline:
        # With the agents its steps run, under keys that mean nothing outside the file.
        step_agents = await agent_bundle.load_step_agents(db, agent)
        if step_agents is None:
            raise _step_agent_gone()
        keys = {a.id: f"agent_{n}" for n, a in enumerate(step_agents, start=1)}
        export_data = AgentExport(
            name=agent.name,
            description=agent.description,
            pipeline=agent_bundle.rewire(agent.pipeline, keys),
            step_agents={keys[a.id]: {f: getattr(a, f) for f in agent_bundle.STEP_AGENT_FIELDS} for a in step_agents},
        )
        return {"status": "success", "data": export_data.model_dump(exclude_none=True)}
    export_data = AgentExport(
        name=agent.name,
        description=agent.description,
        system_prompt=agent.system_prompt,
        model_preference=agent.model_preference,
        tools=agent.tools,
        max_steps=agent.max_steps,
        max_budget=agent.max_budget,
        is_public=agent.is_public,
        output_schema=agent.output_schema,
        guardrails=agent.guardrails,
        memory_notes=agent.memory_notes,
        memory_people=agent.memory_people,
        notes=[{"content": c, "pinned": p} for c, p in (await db.execute(
            select(AgentMemory.content, AgentMemory.pinned)
            .where(AgentMemory.agent_id == agent.id, AgentMemory.kind == "note")
            .order_by(AgentMemory.pinned.desc(), AgentMemory.created_at)
        )).all()] or None,
    )
    return {"status": "success", "data": export_data.model_dump()}


@router.post("/import", status_code=status.HTTP_201_CREATED, summary="Import agent from exported JSON", response_model=AgentResponse)
async def import_agent(
    body: AgentExport,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if body.pipeline:
        # One call can create dozens of agents.
        await check_rate_limit(f"rl:agent_import:{current_user.id}", limit=10, window_seconds=60)
        # The step agents first, then the agent whose steps name them — all or nothing.
        carried = body.step_agents or {}
        for step_agent in carried.values():
            if step_agent.tools:
                await _validate_tools(step_agent.tools, Scope(current_user.id, None))  # imported: personal
        copies = {
            key: Agent(
                user_id=current_user.id, pipeline=null(),
                **{f: getattr(step_agent, f) for f in agent_bundle.STEP_AGENT_FIELDS if f != "guardrails"},
                guardrails=step_agent.guardrails.model_dump() if step_agent.guardrails else None,
            )
            for key, step_agent in carried.items()
        }
        db.add_all(copies.values())
        await db.flush()
        steps = [step.model_dump(exclude_none=True) for step in body.pipeline]
        agent = Agent(
            user_id=current_user.id, name=body.name, description=body.description,
            system_prompt=PIPELINE_PROMPT, model_preference="auto", tools=[],
            pipeline=agent_bundle.rewire(steps, {key: copy.id for key, copy in copies.items()}),
        )
        db.add(agent)
        await db.flush()
        await record_activity(
            db, org_id=None, actor_id=current_user.id, event_type="agent.created", target_type="agent",
            target_id=agent.id, target_name=agent.name, summary=f"imported agent {agent.name}",
            metadata={"via": "import", "steps": len(steps)})
        await db.commit()
        await db.refresh(agent)
        return await _agent_response_named(db, agent)
    # AgentExport inherits AgentCreate; delegate to create_agent directly.
    created = await create_agent(body, current_user, db)
    if not (body.notes or body.memory_notes or body.memory_people):
        return created
    from app.core import embeddings
    agent = await db.get(Agent, created["data"]["id"])
    agent.memory_notes, agent.memory_people = body.memory_notes, body.memory_people
    if body.notes:
        try:  # one call for all of them; without vectors they are still used while few, and reindexed nightly
            vectors = await embeddings.embed([n.content for n in body.notes], "document")
            model = embeddings.model_id()
        except Exception:
            vectors, model = [None] * len(body.notes), None
        db.add_all([
            AgentMemory(agent_id=agent.id, kind="note", source="owner", memory_type="note",
                        content=n.content, pinned=n.pinned, embedding=v, embedding_model=model if v else None)
            for n, v in zip(body.notes, vectors)
        ])
    await db.commit()
    await db.refresh(agent)
    return await _agent_response_named(db, agent)




# ── Instructions from the Prompt Library (docs/PROMPT_LIBRARY_PLAN.md §7.3) ──


@router.post("/{agent_id}/prompt/detach", summary="Make its Prompt Library prompt's text its own instructions",
             response_model=AgentResponse)
async def detach_prompt(
    agent_id: str,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The text its runs get from the prompt (rendered with its values) becomes
    its own system prompt, and the link goes — kept in its History."""
    from app.api.deps import get_single_step_agent
    from app.models.prompt_template import PromptTemplate
    from app.services import prompt_links
    agent = await get_single_step_agent(agent_id, current_user.id, db, user=current_user)
    template = await db.get(PromptTemplate, agent.prompt_template_id) if agent.prompt_template_id else None
    if template is None:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "NO_PROMPT_LINKED", "message": "This agent doesn't use a Prompt Library prompt"})
    await prompt_links.detach(db, agent, template)
    await db.commit()
    await db.refresh(agent)
    return await _agent_response_named(db, agent)


class SaveToLibrary(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


@router.post("/{agent_id}/prompt/save-to-library", status_code=status.HTTP_201_CREATED,
             summary="Make its own instructions a Prompt Library prompt, and use it", response_model=AgentResponse)
async def save_prompt_to_library(
    agent_id: str,
    body: SaveToLibrary,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """A prompt with its system prompt as v1 — yours for a personal agent; the
    organization's for an organization's agent (its owner or an admin only) —
    and the agent follows its live version from now on."""
    from app.api.deps import get_single_step_agent
    from app.core import agent_history, org_scope
    from app.models.prompt_template import PromptTemplate, PromptTemplateVersion
    from app.services.prompt_render import content_hash, estimate_tokens
    await check_rate_limit(f"rl:prompt:{current_user.id}", limit=20, window_seconds=3600)
    agent = await get_single_step_agent(agent_id, current_user.id, db, user=current_user)
    if agent.prompt_template_id:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "PROMPT_ALREADY_LINKED", "message": "This agent already uses a Prompt Library prompt"})
    if agent.org_id and not await org_scope.can_share_with_org(db, current_user.id, agent.org_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "ORG_ADMIN_REQUIRED",
            "message": "An organization's agent uses its organization's prompts; only its owner or an admin adds one"})
    # A personal agent uses its owner's own prompts: only they can make one from it.
    if not agent.org_id and agent.user_id != current_user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "OWNER_REQUIRED", "message": "Only the agent's owner adds its instructions to their Prompt Library"})
    name = body.name.strip()
    clash = (await db.execute(select(PromptTemplate.id).where(
        PromptTemplate.name == name,
        PromptTemplate.org_id == agent.org_id if agent.org_id
        else and_(PromptTemplate.user_id == current_user.id, PromptTemplate.org_id.is_(None))).limit(1))
    ).scalar_one_or_none()
    if clash:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "PROMPT_NAME_EXISTS", "message": "A prompt with this name already exists"})
    template = PromptTemplate(user_id=current_user.id, org_id=agent.org_id, name=name,
                              description=body.description, current_version=1)
    db.add(template)
    await db.flush()
    db.add(PromptTemplateVersion(
        template_id=template.id, version=1, content=agent.system_prompt, variables=[],
        estimated_tokens=estimate_tokens(agent.system_prompt), content_hash=content_hash(agent.system_prompt),
        changelog=f"From the agent “{agent.name[:80]}”", created_by=current_user.id))
    await agent_history.lock(db, agent)
    await agent_history.keep_current(db, agent)
    agent.prompt_template_id = template.id
    agent.prompt_version_pinned = None
    agent.prompt_template_values = {}
    await db.commit()
    await db.refresh(agent)
    return await _agent_response_named(db, agent)
