"""Custom tool CRUD and test endpoints (docs/CUSTOM_TOOLS_PLAN.md)."""

import asyncio
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_active_org, get_current_user
from app.core.database import get_db
from app.core.rate_limit import check_rate_limit, custom_tool_create_rate_limit
from app.models.agent import Agent
from app.models.custom_tool import CustomTool
from app.models.user import User
from app.schemas.custom_tool import (
    CUSTOM_TOOL_LIMITS,
    CustomToolCreate,
    CustomToolOut,
    CustomToolTestRequest,
    CustomToolTestResponse,
    CustomToolTry,
    CustomToolUpdate,
)
from app.core import org_scope
from app.core.json_ops import array_has
from app.tools import custom_templates as tpl
from app.tools import usage as tool_usage
from app.tools.registry import ALL_TOOL_NAMES
from app.utils.audit import record_audit
from app.utils.crypto import encrypt_api_key
from app.utils.query_helpers import escape_like

logger = logging.getLogger(__name__)

router = APIRouter()
# What the Test panel shows of an answer's body (characters).
TEST_BODY_CHARS = 100_000


def _tool_response(tool: CustomTool, can_manage: bool = True, used_by: int = 0) -> dict:
    out = CustomToolOut.model_validate(tool).model_dump()
    # Whose it is, and whether you may change it (core/org_scope).
    out["scope"] = "org" if tool.org_id else "personal"
    out["can_manage"] = can_manage
    out["risk"] = tpl.risk(tool.http_method)
    out["used_by"] = used_by
    out["has_auth"] = tool.auth_type is not None and tool.auth_type != "none"
    # Never expose auth secrets (belt-and-suspenders: schema already excludes these)
    out.pop("auth_config", None)
    out.pop("auth_config_encrypted", None)
    return {"status": "success", "data": out}


def _visibility_filter(user: User, org_data: tuple | None):
    """Custom tools the person sees: their personal ones, and those of the
    organization they are in and have selected — not a viewer (core/org_scope.seen_org)."""
    org_id = org_scope.seen_org(org_data)
    return and_(CustomTool.is_active.is_(True), org_scope.visible(CustomTool, user.id, org_id))


# ── Who uses a tool (docs/CUSTOM_TOOLS_PLAN.md CT1) ─────────


def _agents_in_space(tool: CustomTool):
    """SQL condition on Agent: the live agents that can use *tool* (its space)."""
    if tool.org_id:
        return and_(Agent.is_active.is_(True), Agent.org_id == tool.org_id)
    return and_(Agent.is_active.is_(True), Agent.user_id == tool.user_id, Agent.org_id.is_(None))


async def _agents_using(db: AsyncSession, tool: CustomTool, extra=None, limit: int = tool_usage.MAX_DETACH) -> list[Agent]:
    query = select(Agent).where(_agents_in_space(tool), array_has(Agent.tools, tool.name))
    if extra is not None:
        query = query.where(extra)
    return list((await db.execute(query.order_by(Agent.name).limit(limit))).scalars())


async def _count_using(db: AsyncSession, tool: CustomTool) -> int:
    return (await db.execute(select(func.count()).select_from(Agent).where(
        _agents_in_space(tool), array_has(Agent.tools, tool.name)))).scalar_one()


def _used_by_column():
    """Per tool row of a list: the live agents of its space that have it (GIN on agents.tools)."""
    space = and_(
        Agent.is_active.is_(True),
        func.coalesce(Agent.org_id, "") == func.coalesce(CustomTool.org_id, ""),
        (CustomTool.org_id.is_not(None)) | (Agent.user_id == CustomTool.user_id))
    return (select(func.count()).select_from(Agent).where(space, array_has(Agent.tools, CustomTool.name))
            .correlate(CustomTool).scalar_subquery())



async def _note(db: AsyncSession, tool: CustomTool, user_id: str, event: str, summary: str, **meta) -> None:
    """A change to a custom tool, on the Activity page of its space."""
    from app.utils.activity import record_activity
    await record_activity(db, org_id=tool.org_id, actor_id=user_id, event_type=event, target_type="custom_tool",
                          target_id=tool.id, target_name=tool.display_name or tool.name, summary=summary,
                          metadata=meta or None)

@router.get("", summary="List custom tools")
async def list_custom_tools(
    search: str | None = Query(default=None, max_length=200),
    method: str | None = Query(default=None, max_length=10),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    org_data = await get_active_org(current_user, db)
    base_filter = _visibility_filter(current_user, org_data)

    query = (
        select(CustomTool, _used_by_column().label("used_by"))
        .where(base_filter)
        .order_by(CustomTool.created_at.desc())
        .limit(100)
    )

    if search:
        pattern = f"%{escape_like(search)}%"
        query = query.where(or_(
            CustomTool.name.ilike(pattern),
            CustomTool.display_name.ilike(pattern),
            CustomTool.description.ilike(pattern),
        ))
    if method:
        query = query.where(CustomTool.http_method == method.upper())

    rows = (await db.execute(query)).all()

    # The organization's tools are its owner's and admins' to change: one role lookup.
    manages_org = bool(org_data) and org_data[0].role in org_scope.MANAGERS
    data = [_tool_response(t, can_manage=(manages_org if t.org_id else t.user_id == current_user.id),
                           used_by=used or 0)["data"]
            for t, used in rows]

    return {"status": "success", "data": data}


def _require_plan(tier: str | None, org: bool) -> None:
    if (tier or "free") == "free":
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "PLAN_REQUIRED",
            "message": ("The organization's plan doesn't include custom tools — they come with Pro or Business"
                        if org else "Custom tools come with a Pro or Business plan")})


def _space(user_id: str, org_id: str | None):
    """SQL condition: a space's tools in use — a person's own, or an organization's."""
    if org_id:
        return and_(CustomTool.org_id == org_id, CustomTool.is_active.is_(True))
    return and_(CustomTool.user_id == user_id, CustomTool.org_id.is_(None), CustomTool.is_active.is_(True))


def _name_exists(name: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, {
        "code": "NAME_EXISTS", "message": f"A custom tool named '{name}' already exists here"})


async def _check_placeholders(db: AsyncSession, user_id: str, org_id: str | None, *, url: str, headers: dict | None,
                              query: dict | None, body: object, schema: dict, auth: dict | None) -> None:
    """Every {{name}} is a parameter or a secret of the tool's space (Q4):
    anything else would be sent empty."""
    from app.models.secret import Secret
    names = tpl.placeholders(url, headers, query, body, auth) - tpl.params_of(schema)
    if not names:
        return
    found = set((await db.execute(select(Secret.name).where(
        Secret.name.in_(names), Secret.is_active.is_(True),
        org_scope.usable(Secret, org_scope.Scope(user_id, org_id))))).scalars())
    missing = sorted(names - found)
    if missing:
        where = "the organization's Secrets" if org_id else "your Secrets"
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {
            "code": "PLACEHOLDER_UNKNOWN", "names": missing,
            "message": f"{', '.join('{{' + n + '}}' for n in missing)} isn't a parameter, and there's no such "
                       f"secret in {where} (or it's turned off). Add a parameter of that name, or the secret first"})


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a custom tool")
async def create_custom_tool(
    body: CustomToolCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(custom_tool_create_rate_limit),
) -> dict:
    if body.name in ALL_TOOL_NAMES:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "NAME_RESERVED", "message": f"'{body.name}' is a built-in tool name"})

    org_id, tier = None, current_user.tier
    if body.org_tool:
        org_data = await get_active_org(current_user, db)
        if not org_data:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, {
                "code": "NOT_IN_ORG", "message": "You are not in an organization"})
        _, org = org_data
        # The organization's tools are its owner's and admins' to add (core/org_scope).
        if not await org_scope.can_share_with_org(db, current_user.id, org.id):
            raise HTTPException(status.HTTP_403_FORBIDDEN, {
                "code": "ORG_ADMIN_REQUIRED",
                "message": "Only the organization's owner or an admin can add its tools"})
        org_id, tier = org.id, org.tier
    # The plan and the limit are the space's (docs/PENDING_DECISIONS.md B2).
    _require_plan(tier, bool(org_id))
    limit = CUSTOM_TOOL_LIMITS.get(tier, 20)
    count = (await db.execute(select(func.count()).select_from(CustomTool).where(
        _space(current_user.id, org_id)))).scalar_one()
    if count >= limit:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "LIMIT_REACHED",
            "message": (f"The organization has {count} custom tools — the most its {tier} plan allows" if org_id
                        else f"You have {count} custom tools — the most your {tier} plan allows")})
    if (await db.execute(select(CustomTool.id).where(
            _space(current_user.id, org_id), CustomTool.name == body.name).limit(1))).scalar_one_or_none():
        raise _name_exists(body.name)
    await _check_placeholders(db, current_user.id, org_id, url=body.url_template, headers=body.headers_template,
                              query=body.query_params_template, body=body.body_template,
                              schema=body.input_schema, auth=body.auth_config)

    # Encrypt auth secrets before storage
    encrypted_auth = None
    if body.auth_config and body.auth_type and body.auth_type != "none":
        encrypted_auth = await asyncio.to_thread(encrypt_api_key, json.dumps(body.auth_config))

    tool = CustomTool(
        user_id=current_user.id,
        org_id=org_id,
        name=body.name,
        display_name=body.display_name,
        description=body.description,
        input_schema=body.input_schema,
        http_method=body.http_method,
        url_template=body.url_template,
        headers_template=body.headers_template,
        body_template=body.body_template,
        query_params_template=body.query_params_template,
        auth_type=body.auth_type,
        auth_config_encrypted=encrypted_auth,
        timeout_seconds=body.timeout_seconds,
        test_payload=body.test_payload,
        ask_before=body.ask_before if body.ask_before is not None else body.http_method != "GET",
    )
    db.add(tool)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise _name_exists(body.name)
    await record_audit(db, current_user.id, "custom_tool.created", request=request,
                       details=f"tool={tool.id} name={tool.name!r} org={org_id} method={tool.http_method}")
    await _note(db, tool, current_user.id, "custom_tool.created",
                f"created custom tool {tool.display_name or tool.name}", method=tool.http_method)
    await db.commit()
    await db.refresh(tool)
    return _tool_response(tool)


@router.get("/{tool_id}", summary="Get custom tool by ID")
async def get_custom_tool(
    tool_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tool = await _get_owned_custom_tool(tool_id, current_user, db)
    return _tool_response(tool, can_manage=await org_scope.can_manage(db, current_user.id, tool),
                          used_by=await _count_using(db, tool))


@router.put("/{tool_id}", summary="Update a custom tool")
async def update_custom_tool(
    tool_id: str,
    body: CustomToolUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tool = await _get_owned_custom_tool(tool_id, current_user, db)

    # Your personal tool, or the organization's as its owner or an admin — not
    # whoever made it (someone who has left can't repoint it: docs/ORG_PLAN.md F12).
    if not await org_scope.can_manage(db, current_user.id, tool):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ORG_ADMIN_REQUIRED", "message": "Only the organization's owner or an admin can change its tools"},
        )

    updates = body.model_dump(exclude_unset=True)
    shape = ("url_template", "headers_template", "query_params_template", "body_template", "input_schema",
             "auth_config")
    if any(k in updates for k in shape):
        await _check_placeholders(
            db, tool.user_id if not tool.org_id else current_user.id, tool.org_id,
            url=updates.get("url_template", tool.url_template),
            headers=updates.get("headers_template", tool.headers_template),
            query=updates.get("query_params_template", tool.query_params_template),
            body=updates.get("body_template", tool.body_template),
            schema=updates.get("input_schema", tool.input_schema), auth=updates.get("auth_config"))

    # Encrypt auth_config if provided
    if "auth_config" in updates and updates["auth_config"]:
        auth_type = updates.get("auth_type", tool.auth_type)
        if auth_type and auth_type != "none":
            updates["auth_config_encrypted"] = await asyncio.to_thread(
                encrypt_api_key, json.dumps(updates.pop("auth_config")))
        else:
            updates.pop("auth_config", None)
    else:
        updates.pop("auth_config", None)

    changed = sorted(k for k, v in updates.items() if getattr(tool, k, None) != v and k != "auth_config_encrypted")
    if "auth_config_encrypted" in updates:
        changed.append("auth_config")
    for field, value in updates.items():
        setattr(tool, field, value)
    if "ask_before" in changed and updates.get("ask_before") is False:
        await record_audit(db, current_user.id, "custom_tool.runs_without_asking", request=request,
                           details=f"tool={tool.id} name={tool.name!r} org={tool.org_id}")
        await _note(db, tool, current_user.id, "custom_tool.unattended",
                    f"let custom tool {tool.display_name or tool.name} run without asking")
    if changed:
        await record_audit(db, current_user.id, "custom_tool.updated", request=request,
                           details=f"tool={tool.id} name={tool.name!r} org={tool.org_id} changed={','.join(changed)}")
        await _note(db, tool, current_user.id, "custom_tool.updated",
                    f"edited custom tool {tool.display_name or tool.name}", changed=changed)

    await db.commit()
    await db.refresh(tool)
    return _tool_response(tool)


@router.delete("/{tool_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a custom tool (soft delete)")
async def delete_custom_tool(
    tool_id: str,
    request: Request,
    detach: bool = Query(False, description="Take it out of the agents that have it first"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    tool = await _get_owned_custom_tool(tool_id, current_user, db)

    if not await org_scope.can_manage(db, current_user.id, tool):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ORG_ADMIN_REQUIRED", "message": "Only the organization's owner or an admin can delete its tools"},
        )

    # Agents that have it would lose it without a word: refused (409, which
    # agents) unless ``detach`` takes it out of them first (Q6).
    in_use = await _count_using(db, tool)
    if in_use and not detach:
        from app.core.agent_access import accessible_agents
        seen = await _agents_using(db, tool, extra=accessible_agents(current_user.id), limit=20)
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "CUSTOM_TOOL_IN_USE", "agents": in_use, "names": [a.name for a in seen],
            "message": f"{in_use} agent{'s use' if in_use > 1 else ' uses'} this tool. Deleting it can take it "
                       "out of those agents first"})
    if in_use > tool_usage.MAX_DETACH:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "CUSTOM_TOOL_IN_USE", "agents": in_use,
            "message": f"More than {tool_usage.MAX_DETACH} agents use this tool"})
    detached = 0
    if in_use:
        from html import escape
        detached = await tool_usage.detach(
            db, await _agents_using(db, tool), {tool.name}, current_user.id, event="custom_tool_removed",
            title=f"Custom tool “{escape(tool.display_name[:80])}” was deleted")
    tool.is_active = False
    await record_audit(db, current_user.id, "custom_tool.deleted", request=request,
                       details=f"tool={tool.id} name={tool.name!r} org={tool.org_id} detached={detached}")
    await _note(db, tool, current_user.id, "custom_tool.deleted", f"deleted custom tool {tool.display_name or tool.name}",
                **({"agents": detached} if detached else {}))
    await db.commit()


@router.get("/{tool_id}/usage", summary="Agents that use a custom tool, and how it does")
async def custom_tool_usage(
    tool_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The agents of its space that have it — by name only those the person
    may use (the rest are a count) — and its calls, errors and median time
    over the last 30 days of those agents' runs."""
    from app.core.agent_access import accessible_agents
    tool = await _get_owned_custom_tool(tool_id, current_user, db)
    everyone = await _agents_using(db, tool)
    visible = {a.id for a in await _agents_using(db, tool, extra=accessible_agents(current_user.id))}
    numbers = (await tool_usage.stats(db, [tool.name], [a.id for a in everyone])).get(tool.name) or {
        "calls": 0, "errors": 0, "median_ms": None}
    agents = [{"id": a.id, "name": a.name,
               "asks_before": tool.name in ((a.approval_config or {}).get("tools") or [])
               and bool((a.approval_config or {}).get("enabled"))}
              for a in everyone if a.id in visible]
    return {"status": "success", "data": {
        "days": tool_usage.STATS_DAYS, "agents": agents, "others": len(everyone) - len(agents), **numbers}}


def _test_out(r) -> dict:
    """An HttpResult for the Test panel: credentials masked, the body cut."""
    text = r.mask(r.body.decode("utf-8", errors="replace"))
    return CustomToolTestResponse(
        status_code=r.status, reason=r.reason, headers={k: r.mask(v) for k, v in r.headers.items()},
        body=text[:TEST_BODY_CHARS], truncated=len(text) > TEST_BODY_CHARS, latency_ms=r.latency_ms,
        is_error=r.status >= 400, error_message=None,
        request={"method": r.method, "url": r.request_url, "headers": r.request_headers},
    ).model_dump()


async def _run_test(executor, input_params: dict) -> dict:
    from app.tools.custom_tool_executor import CallError
    try:
        r = await asyncio.wait_for(executor.call(input_params), timeout=executor.timeout_seconds)
    except CallError as exc:
        return CustomToolTestResponse(status_code=0, headers={}, body="", latency_ms=0, is_error=True,
                                      error_message=exc.message).model_dump()
    except TimeoutError:
        return CustomToolTestResponse(status_code=0, headers={}, body="", latency_ms=0, is_error=True,
                                      error_message=f"It didn't answer within {executor.timeout_seconds} s").model_dump()
    return _test_out(r)


@router.post("/try", summary="Try a custom tool before saving it")
async def try_custom_tool(
    body: CustomToolTry,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The editor's "Try it": the tool as written, checked as it would be
    saved, run in the space it will have (its secrets). Editing a saved tool
    (``tool_id``, which you must manage) reuses its saved credentials."""
    await check_rate_limit(f"rl:tool_test:{current_user.id}", limit=10, window_seconds=60)
    draft = body.tool
    org_id, tier = None, current_user.tier
    saved_auth = None
    if body.tool_id:
        saved = await _get_owned_custom_tool(body.tool_id, current_user, db)
        if not await org_scope.can_manage(db, current_user.id, saved):
            raise HTTPException(status.HTTP_403_FORBIDDEN, {
                "code": "ORG_ADMIN_REQUIRED", "message": "Only the organization's owner or an admin can test its tools"})
        org_id = saved.org_id
        if draft.auth_config is None and draft.auth_type == saved.auth_type:
            saved_auth = saved.auth_config_encrypted
    elif draft.org_tool:
        org_data = await get_active_org(current_user, db)
        if not org_data or not await org_scope.can_share_with_org(db, current_user.id, org_data[1].id):
            raise HTTPException(status.HTTP_403_FORBIDDEN, {
                "code": "ORG_ADMIN_REQUIRED", "message": "Only the organization's owner or an admin can add its tools"})
        org_id = org_data[1].id
    if org_id:
        from app.models.organization import Organization
        tier = (await db.execute(select(Organization.tier).where(Organization.id == org_id))).scalar_one_or_none()
    _require_plan(tier, bool(org_id))
    await _check_placeholders(db, current_user.id, org_id, url=draft.url_template, headers=draft.headers_template,
                              query=draft.query_params_template, body=draft.body_template,
                              schema=draft.input_schema, auth=draft.auth_config)

    from app.tools.custom_tool_executor import CustomToolExecutor
    executor = CustomToolExecutor(
        tool_name=draft.name, tool_description=draft.description, tool_input_schema=draft.input_schema,
        http_method=draft.http_method, url_template=draft.url_template, headers_template=draft.headers_template,
        body_template=draft.body_template, query_params_template=draft.query_params_template,
        auth_type=draft.auth_type, auth_config=None if saved_auth else (draft.auth_config or {}),
        auth_config_encrypted=saved_auth, timeout_seconds=draft.timeout_seconds)
    executor.set_run_context("try", current_user.id, org_id)
    return {"status": "success", "data": await _run_test(executor, body.input_params)}


@router.post("/{tool_id}/test", summary="Test a custom tool with sample input")
async def test_custom_tool(
    tool_id: str,
    body: CustomToolTestRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Run it as an agent of its space would — its secrets included — and
    show the answer, credentials masked. Its managers only (Q3): an answer
    may echo what it was sent."""
    # Rate limit: 10 tool tests per minute per user (prevents HTTP proxy abuse)
    await check_rate_limit(f"rl:tool_test:{current_user.id}", limit=10, window_seconds=60)

    tool = await _get_owned_custom_tool(tool_id, current_user, db)
    if not await org_scope.can_manage(db, current_user.id, tool):
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "ORG_ADMIN_REQUIRED", "message": "Only the organization's owner or an admin can test its tools"})

    from app.tools.custom_tool_executor import CustomToolExecutor
    executor = CustomToolExecutor.from_model(tool)
    executor.set_run_context("test", current_user.id, tool.org_id)
    return {"status": "success", "data": await _run_test(executor, body.input_params)}


async def _get_owned_custom_tool(tool_id: str, user: User, db: AsyncSession) -> CustomTool:
    """Fetch a custom tool the user has access to (personal or org)."""
    org_data = await get_active_org(user, db)
    base_filter = _visibility_filter(user, org_data)

    result = await db.execute(
        select(CustomTool).where(and_(CustomTool.id == tool_id, base_filter))
    )
    tool = result.scalar_one_or_none()
    if not tool:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "CUSTOM_TOOL_NOT_FOUND", "message": "Custom tool not found"},
        )
    return tool
