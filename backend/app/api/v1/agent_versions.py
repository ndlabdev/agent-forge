from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, func

from app.api.deps import get_current_user, get_owned_agent
from app.api.v1.agents import _agent_response_named, _settle_approval, _validate_pipeline
from app.core import agent_history
from app.schemas.pipeline import has_approval_step
from app.core.rate_limit import check_rate_limit
from app.tools.registry import get_active_tool_names
from app.utils.activity import record_activity
from app.core.database import get_db
from app.core.agent_access import delegable
from app.models.agent import Agent
from app.models.agent_version import AgentVersion
from app.models.user import User
from app.schemas.agent_version import AgentVersionDiff, AgentVersionOut, AgentVersionSummary
from app.schemas.responses import (
    AgentRestoreResponse,
    AgentVersionDiffResponse,
    AgentVersionListResponse,
    AgentVersionResponse,
)
from app.utils.pagination import decode_cursor, encode_cursor

router = APIRouter()


@router.get(
    "/{agent_id}/versions",
    summary="List agent version history",
    response_model=AgentVersionListResponse,
)
async def list_versions(
    agent_id: str,
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_owned_agent(agent_id, current_user.id, db)

    query = (
        select(AgentVersion)
        .where(AgentVersion.agent_id == agent_id)
        .order_by(AgentVersion.created_at.desc(), AgentVersion.id.desc())
        .limit(limit + 1)
    )

    if cursor:
        cursor_ts, cursor_id = decode_cursor(cursor)
        query = query.where(
            or_(
                AgentVersion.created_at < cursor_ts,
                and_(AgentVersion.created_at == cursor_ts, AgentVersion.id < cursor_id),
            )
        )

    total = (
        await db.execute(
            select(func.count()).select_from(AgentVersion).where(AgentVersion.agent_id == agent_id)
        )
    ).scalar() or 0

    result = await db.execute(query)
    versions = result.scalars().all()

    has_more = len(versions) > limit
    items = versions[:limit]
    next_cursor = encode_cursor(items[-1].created_at, items[-1].id) if has_more and items else None

    # What each version changed, against the one before it (the row read past
    # the page is the last one's predecessor). The oldest kept has none to compare with.
    kept = [agent_history.of_version(v) for v in versions]
    data = []
    for i, v in enumerate(items):
        row = AgentVersionSummary.model_validate(v).model_dump()
        row["changed"] = agent_history.differences(kept[i + 1], kept[i]) if i + 1 < len(kept) else None
        data.append(row)
    # …and what the agent as it is now changed against the newest of them.
    current_changed = (agent_history.differences(kept[0], agent_history.of_agent(agent))
                       if items and not cursor else None)

    return {
        "status": "success",
        "data": data,
        "meta": {"next_cursor": next_cursor, "total": total, "current_changed": current_changed},
    }


@router.get(
    "/{agent_id}/versions/{version_number}",
    summary="Get a specific version snapshot",
    response_model=AgentVersionResponse,
)
async def get_version(
    agent_id: str,
    version_number: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(AgentVersion).where(
            and_(AgentVersion.agent_id == agent_id, AgentVersion.version == version_number)
        )
    )
    version = result.scalar_one_or_none()
    if not version:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "VERSION_NOT_FOUND", "message": f"Version {version_number} not found"},
        )

    return {
        "status": "success",
        "data": AgentVersionOut.model_validate(version).model_dump(),
    }


@router.post(
    "/{agent_id}/versions/{version_number}/restore",
    summary="Restore agent to a previous version",
    response_model=AgentRestoreResponse,
)
async def restore_version(
    agent_id: str,
    version_number: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await check_rate_limit(f"rl:agent_restore:{current_user.id}", limit=20, window_seconds=60)
    agent = await get_owned_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(AgentVersion).where(
            and_(AgentVersion.agent_id == agent_id, AgentVersion.version == version_number)
        )
    )
    old_version = result.scalar_one_or_none()
    if not old_version:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "VERSION_NOT_FOUND", "message": f"Version {version_number} not found"},
        )

    # A multi-step agent stays one. A version saved before steps were kept has
    # none: restoring it brings back the rest and leaves the steps as they are.
    restored = agent_history.of_version(old_version)
    # Guardrails stay as they are: going back to an older prompt must not
    # quietly turn a protection off (they're in the version for the record).
    for field in agent_history.HISTORY_ONLY_FIELDS:
        restored.pop(field, None)
    left_out: list[str] = []
    if agent.pipeline:
        if not restored["pipeline"]:
            restored["pipeline"] = agent.pipeline
        else:
            # The agents its steps named may be gone, or have steps of their own now.
            await _validate_pipeline(db, restored["pipeline"], owner_id=agent.user_id, org_id=agent.org_id,
                                     editor_id=current_user.id, agent_id=agent.id)
    else:
        restored["pipeline"] = None
        left_out = await _drop_what_is_gone(db, agent, restored, current_user)

    # Restoring never publishes: whether the agent is in the marketplace is
    # decided where that switch is, not by going back to an older version.
    restored["is_public"] = agent.is_public

    await agent_history.lock(db, agent)
    if agent_history.changed(agent, restored):
        await agent_history.keep_current(db, agent)
        for field, value in restored.items():
            setattr(agent, field, value)
        _settle_approval(agent)  # tools may have changed
        await record_activity(
            db, org_id=agent.org_id, actor_id=current_user.id,
            event_type="agent.rolled_back", target_type="agent",
            target_id=agent.id, target_name=agent.name,
            summary=f"brought agent {agent.name} back to version {version_number}",
            metadata={"version": agent.version, "from_version": version_number},
        )
        await db.commit()
        await db.refresh(agent)

    return {**await _agent_response_named(db, agent), "left_out": left_out}


async def _drop_what_is_gone(db: AsyncSession, agent: Agent, restored: dict, user: User) -> list[str]:
    """A version may name things that no longer exist. Rather than refuse the
    whole restore (an old version can't be edited to fit), those are left out
    of *restored* — and said, in words for the person restoring."""
    left_out: list[str] = []

    tools = restored.get("tools") or []
    if tools and not agent_history.same(tools, agent.tools):
        from app.core.org_scope import Scope
        active = await get_active_tool_names(Scope(agent.user_id, agent.org_id))
        gone = [name for name in tools if name not in active]
        if gone:
            restored["tools"] = [name for name in tools if name in active]
            left_out.append(f"{'Tools' if len(gone) > 1 else 'A tool'} no longer available: {', '.join(gone)}.")

    config = restored.get("collaboration_config") or {}
    wanted = config.get("allowed_agent_ids") or []
    if wanted and not agent_history.same(config, agent.collaboration_config):
        rows = (await db.execute(
            select(Agent.id, Agent.approval_config, Agent.pipeline).where(
                Agent.id.in_(wanted), Agent.is_active.is_(True), Agent.id != agent.id,
                delegable(agent.user_id, agent.org_id, user.id))
        )).all()
        usable = {r.id for r in rows
                  if not (r.approval_config or {}).get("enabled") and not has_approval_step(r.pipeline)}
        if len(usable) != len(wanted):
            kept = [aid for aid in wanted if aid in usable]
            restored["collaboration_config"] = {**config, "allowed_agent_ids": kept,
                                                "enabled": bool(config.get("enabled")) and bool(kept)}
            n = len(wanted) - len(kept)
            left_out.append(f"{n} agent{'s' if n > 1 else ''} it handed work to can no longer be used for that.")

    # Its Prompt Library link as the version had it — if its runs could still
    # use it (prompt of the agent's scope, released version, values that fit).
    template_id = restored.get("prompt_template_id")
    if template_id:
        from app.api.v1.prompt_templates import check_agent_link
        try:
            await check_agent_link(db, user, agent, template_id, restored.get("prompt_version_pinned"),
                                   restored.get("prompt_template_values"))
        except HTTPException:
            restored.update(prompt_template_id=None, prompt_version_pinned=None, prompt_template_values=None)
            left_out.append("The Prompt Library prompt it used can't be used by it any more; "
                            "the prompt text of that version is used instead.")

    return left_out


@router.get(
    "/{agent_id}/versions/{version_number}/diff",
    summary="Diff a version against current (or another version)",
    response_model=AgentVersionDiffResponse,
)
async def diff_version(
    agent_id: str,
    version_number: int,
    compare_to: int | None = Query(default=None, description="Compare to another version instead of current"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_owned_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(AgentVersion).where(
            and_(AgentVersion.agent_id == agent_id, AgentVersion.version == version_number)
        )
    )
    old_version = result.scalar_one_or_none()
    if not old_version:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "VERSION_NOT_FOUND", "message": f"Version {version_number} not found"},
        )

    # Determine what to compare against
    if compare_to is not None:
        result2 = await db.execute(
            select(AgentVersion).where(
                and_(AgentVersion.agent_id == agent_id, AgentVersion.version == compare_to)
            )
        )
        new_source = result2.scalar_one_or_none()
        if not new_source:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "VERSION_NOT_FOUND", "message": f"Version {compare_to} not found"},
            )
    else:
        new_source = agent

    old = agent_history.of_version(old_version)
    new = agent_history.of_agent(new_source) if isinstance(new_source, Agent) else agent_history.of_version(new_source)
    diffs = [AgentVersionDiff(field=field, old=old[field], new=new[field]).model_dump()
             for field in agent_history.differences(old, new)]

    return {"status": "success", "data": diffs}
