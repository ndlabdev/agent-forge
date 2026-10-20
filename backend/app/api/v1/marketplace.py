from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core import agent_bundle
from app.core.marketplace_safety import available_tools, public_name, safe_approval_config, split_tools
from app.core.database import get_db, get_read_db
from app.core.rate_limit import check_rate_limit
from app.models.agent import Agent
from app.models.user import User
from app.schemas.agent import AgentOut, MarketplaceAgentOut
from app.schemas.responses import CloneResponse, MarketplaceAgentResponse, MarketplaceListResponse
from app.utils.pagination import decode_cursor, encode_cursor
from app.tools.registry import get_active_tool_names
from app.utils.query_helpers import escape_like

_CLONE_FIELDS = [
    "name", "description", "system_prompt", "model_preference",
    "tools", "max_steps", "max_budget", "output_schema", "guardrails",
]

router = APIRouter()


def _marketplace_agent(agent: Agent, creator_name: str | None, viewer_id: str) -> dict:
    data = MarketplaceAgentOut(
        id=agent.id,
        name=agent.name,
        description=agent.description,
        model_preference=agent.model_preference,
        tools=agent.tools,
        clone_count=agent.clone_count,
        avg_rating=float(agent.avg_rating),
        review_count=agent.review_count,
        creator_name=public_name(creator_name),
        is_mine=agent.user_id == viewer_id,
        step_count=len(agent.pipeline) if agent.pipeline else None,
        created_at=agent.created_at,
        updated_at=agent.updated_at,
    ).model_dump()
    return data


@router.get("", summary="Browse public agents", response_model=MarketplaceListResponse)
async def list_marketplace(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=200),
    model: str | None = Query(default=None),
    tool: str | None = Query(default=None),
    include_total: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_read_db),
) -> dict:
    base_filter = and_(Agent.is_public == True, Agent.is_active == True)  # noqa: E712

    query = (
        select(Agent, User.name.label("creator_name"))
        .join(User, Agent.user_id == User.id)
        .where(base_filter)
        .order_by(Agent.created_at.desc(), Agent.id.desc())
        .limit(limit + 1)
    )

    filters = []
    if search:
        pattern = f"%{escape_like(search)}%"
        filters.append(or_(Agent.name.ilike(pattern), Agent.description.ilike(pattern)))
    if model:
        filters.append(Agent.model_preference == model)
    if tool:
        active_tools = await get_active_tool_names()
        if tool not in active_tools:
            raise HTTPException(status_code=400, detail={"code": "INVALID_TOOL", "message": f"Unknown tool: {tool}"})
        filters.append(Agent.tools.contains([tool]))

    for f in filters:
        query = query.where(f)

    if cursor:
        cursor_ts, cursor_id = decode_cursor(cursor)
        query = query.where(
            or_(
                Agent.created_at < cursor_ts,
                and_(Agent.created_at == cursor_ts, Agent.id < cursor_id),
            )
        )

    total: int | None = None
    if include_total:
        # DB-8: cache the count for 30s — marketplace browsing reloads often
        # but a stale total is acceptable, and the COUNT(*) is the expensive
        # part of this endpoint as the public catalog grows.
        from app.core.response_cache import cache_get, cache_set
        cache_key = f"marketplace:count:{search or ''}:{model or ''}:{tool or ''}"
        cached = await cache_get(cache_key)
        if cached is not None:
            total = int(cached)
        else:
            count_query = select(func.count()).select_from(Agent).where(base_filter)
            for f in filters:
                count_query = count_query.where(f)
            total = (await db.execute(count_query)).scalar() or 0
            await cache_set(cache_key, total, ttl_seconds=30)

    result = await db.execute(query)
    rows = result.all()

    has_more = len(rows) > limit
    items = rows[:limit]
    next_cursor = encode_cursor(items[-1][0].created_at, items[-1][0].id) if has_more and items else None

    data = [_marketplace_agent(agent, creator_name, current_user.id) for agent, creator_name in items]

    return {
        "status": "success",
        "data": data,
        "meta": {"next_cursor": next_cursor, "total": total},
    }


@router.get("/{agent_id}", summary="View public agent details", response_model=MarketplaceAgentResponse)
async def get_marketplace_agent(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_read_db),
) -> dict:
    result = await db.execute(
        select(Agent, User.name.label("creator_name"))
        .join(User, Agent.user_id == User.id)
        .where(and_(Agent.id == agent_id, Agent.is_public == True, Agent.is_active == True))  # noqa: E712
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Public agent not found"},
        )

    agent, creator_name = row
    return {"status": "success", "data": _marketplace_agent(agent, creator_name, current_user.id)}


@router.post("/{agent_id}/clone", status_code=status.HTTP_201_CREATED, summary="Clone a public agent", response_model=CloneResponse)
async def clone_marketplace_agent(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Rate limit: 10 clones per minute per user
    await check_rate_limit(f"rl:clone:{current_user.id}", limit=10, window_seconds=60)

    result = await db.execute(
        select(Agent).where(
            and_(Agent.id == agent_id, Agent.is_public == True, Agent.is_active == True)  # noqa: E712
        )
    )
    source = result.scalar_one_or_none()
    if not source:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Public agent not found"},
        )

    # Truncate name to fit 200-char limit with " (Clone)" suffix
    clone_suffix = " (Clone)"
    max_name_len = 200 - len(clone_suffix)
    clone_name = f"{source.name[:max_name_len]}{clone_suffix}"

    # The copy keeps only tools this account can use, and asks before every
    # tool that acts outside (core/marketplace_safety) — whatever the source did.
    available = await available_tools(current_user.id)
    left_out: list[str] = []
    asks_before: list[str] = []

    def safe_copy(fields: dict) -> dict:
        kept, dropped = split_tools(fields.get("tools"), available)
        left_out.extend(t for t in dropped if t not in left_out)
        approval = safe_approval_config(kept, fields.pop("approval_config", None))
        asks_before.extend(t for t in (approval or {}).get("tools", []) if t not in asks_before)
        return {**fields, "tools": kept, "approval_config": approval}

    steps = None
    if source.pipeline:
        # Its steps run agents of its owner: the clone gets its own copy of each
        # (private, like the clone), and its steps name those copies.
        step_agents = await agent_bundle.load_step_agents(db, source)
        if step_agents is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "CLONE_UNAVAILABLE",
                        "message": "This agent can't be cloned right now: one of its steps needs fixing by its owner"},
            )
        copies = {
            a.id: Agent(user_id=current_user.id, is_public=False, **safe_copy(
                {f: getattr(a, f) for f in (*agent_bundle.STEP_AGENT_FIELDS, "approval_config")}))
            for a in step_agents
        }
        db.add_all(copies.values())
        await db.flush()
        steps = agent_bundle.rewire(source.pipeline, {old: copy.id for old, copy in copies.items()})

    clone = Agent(
        user_id=current_user.id,
        source_agent_id=source.id,
        **safe_copy({f: getattr(source, f) for f in (*_CLONE_FIELDS, "approval_config")}),
    )
    clone.name = clone_name
    clone.is_public = False
    if steps:
        clone.pipeline = steps

    # Atomic increment to avoid race conditions
    await db.execute(
        update(Agent).where(Agent.id == agent_id).values(clone_count=Agent.clone_count + 1)
    )

    db.add(clone)
    await db.commit()
    await db.refresh(clone)

    return {
        "status": "success",
        "data": AgentOut.model_validate(clone).model_dump(),
        "meta": {"left_out": left_out, "asks_before": asks_before},
    }
