from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, func, null, delete

from app.core.agent_access import Access, accessible_agents, delegable, org_role, step_space
from app.api.deps import get_active_org, get_current_user, get_owned_agent, require_scope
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
from app.schemas.responses import AgentExportResponse, AgentListResponse, AgentResponse
from app.utils.pagination import encode_cursor, decode_cursor
from app.tools.registry import get_active_tool_names
from app.utils.activity import record_activity
from app.utils.query_helpers import escape_like

from app.core.org_scope import Scope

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

    query = (
        select(Agent)
        .where(base_filter)
        .order_by(Agent.created_at.desc(), Agent.id.desc())
        .limit(limit + 1)
    )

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

    if cursor:
        cursor_ts, cursor_id = decode_cursor(cursor)
        query = query.where(
            or_(
                Agent.created_at < cursor_ts,
                and_(Agent.created_at == cursor_ts, Agent.id < cursor_id),
            )
        )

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
    next_cursor = encode_cursor(items[-1].created_at, items[-1].id) if has_more and items else None

    return {
        "status": "success",
        "data": await _with_access(db, current_user.id, items,
                                   await _name_step_agents(db, [AgentOut.model_validate(a).model_dump() for a in items])),
        "meta": {"next_cursor": next_cursor, "total": total},
    }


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
        guardrails=body.guardrails.model_dump() if body.guardrails else None,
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
    await db.commit()
    await db.refresh(agent)

    if agent.org_id:
        await record_activity(
            db, org_id=agent.org_id, actor_id=current_user.id,
            event_type="agent.created", target_type="agent",
            target_id=agent.id, target_name=agent.name,
            summary=f"created agent {agent.name}",
        )
        await db.commit()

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


@router.get("/{agent_id}", summary="Get agent by ID", response_model=AgentResponse)
async def get_agent(
    agent_id: str,
    current_user: User = Depends(require_scope("agents:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_owned_agent(agent_id, current_user.id, db, need=Access.USE)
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
    if agent_history.changed(agent, updates):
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
                   f"injection={g.get('injection', {}).get('mode')} terms={g.get('blocked_terms', {}).get('mode')}"
                   if g else "off")
        await record_audit(db, current_user.id, "agent_guardrails_updated", details=f"agent={agent.id} {summary}")

    await db.commit()
    await db.refresh(agent)
    if "name" in updates:
        from app.core.widgets import forget_agent_views
        await forget_agent_views(db, agent.id)

    if agent.org_id:
        await record_activity(
            db, org_id=agent.org_id, actor_id=current_user.id,
            event_type="agent.updated", target_type="agent",
            target_id=agent.id, target_name=agent.name,
            summary=f"updated agent {agent.name}",
        )
        await db.commit()

    return await _agent_response_named(db, agent)


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete an agent (soft delete)")
async def delete_agent(
    agent_id: str,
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
    agent.is_active = False
    # Its memory goes with it: a deleted agent's notes and saved runs serve no one.
    await db.execute(delete(AgentMemory).where(AgentMemory.agent_id == agent.id))
    await db.commit()
    from app.core.widgets import forget_agent_views
    await forget_agent_views(db, agent_id)

    if agent_org_id:
        await record_activity(
            db, org_id=agent_org_id, actor_id=current_user.id,
            event_type="agent.deleted", target_type="agent",
            target_id=agent_id, target_name=agent_name,
            summary=f"deleted agent {agent_name}",
        )
        await db.commit()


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
        await db.commit()
        await db.refresh(agent)
        return await _agent_response_named(db, agent)
    # AgentExport inherits AgentCreate; delegate to create_agent directly.
    created = await create_agent(body, current_user, db)
    if not (body.notes or body.memory_notes or body.memory_people):
        return created
    from app.core import embeddings, memory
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
