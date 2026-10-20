from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import check_rate_limit
from app.models.agent import Agent
from app.models.agent_template import AgentTemplate
from app.models.user import User
from app.schemas.agent import AgentOut
from app.schemas.agent_template import AgentTemplateOut
from app.schemas.responses import AgentResponse, AgentTemplateListResponse

router = APIRouter()


@router.get(
    "",
    summary="List all agent templates",
    response_model=AgentTemplateListResponse,
)
async def list_templates(
    category: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Templates are static catalog data (rarely updated). Cache 1h.
    # See PRODUCTION_AUDIT DB-7. Admin writes should call cache_invalidate("templates:*").
    from app.core.response_cache import cache_get, cache_set
    cache_key = f"templates:{category or 'all'}"
    cached = await cache_get(cache_key)
    if cached is not None:
        return cached

    query = select(AgentTemplate).order_by(AgentTemplate.category, AgentTemplate.name).limit(100)
    if category:
        query = query.where(AgentTemplate.category == category)

    result = await db.execute(query)
    templates = result.scalars().all()

    payload = {
        "status": "success",
        "data": [AgentTemplateOut.model_validate(t).model_dump() for t in templates],
    }
    await cache_set(cache_key, payload, ttl_seconds=3600)
    return payload


@router.post(
    "/{template_id}/clone",
    status_code=status.HTTP_201_CREATED,
    summary="Create a new agent from a template",
    response_model=AgentResponse,
)
async def clone_template(
    template_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Rate limit: 10 template clones per minute per user
    await check_rate_limit(f"rl:tpl_clone:{current_user.id}", limit=10, window_seconds=60)

    result = await db.execute(
        select(AgentTemplate).where(AgentTemplate.id == template_id)
    )
    template = result.scalar_one_or_none()
    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TEMPLATE_NOT_FOUND", "message": "Template not found"},
        )

    # Only tools this account can use; every tool that acts outside asks first
    # (core/marketplace_safety, docs/MARKETPLACE_PLAN.md MK0).
    from app.core.marketplace_safety import available_tools, safe_approval_config, split_tools
    tools, _left_out = split_tools(template.tools, await available_tools(current_user.id))
    agent = Agent(
        user_id=current_user.id,
        name=template.name,
        description=template.description,
        system_prompt=template.system_prompt,
        model_preference=template.model_preference,
        tools=tools,
        approval_config=safe_approval_config(tools),
        max_steps=template.max_steps,
        max_budget=float(template.max_budget),
    )
    db.add(agent)
    await db.commit()
    await db.refresh(agent)

    return {
        "status": "success",
        "data": AgentOut.model_validate(agent).model_dump(),
    }
