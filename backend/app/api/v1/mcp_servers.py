"""MCP Server CRUD, discovery, and test endpoints."""

import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_active_org, get_current_user
from app.core import org_scope
from app.core.database import get_db
from app.core.rate_limit import check_rate_limit
from app.models.mcp_server import McpServer, McpServerTool
from app.models.user import User
from app.schemas.mcp_server import (
    MCP_SERVER_LIMITS,
    McpDiscoverResponse,
    McpServerCreate,
    McpServerDetailOut,
    McpServerOut,
    McpServerToolOut,
    McpServerUpdate,
    McpToolToggle,
)
from app.tools._ssrf import check_ssrf
from app.tools.mcp import discovery
from app.tools.mcp import headers as mcp_headers
from app.tools.mcp import trust as mcp_trust
from app.tools.mcp.connection import McpConnectError
from app.tools.mcp.naming import new_handle
from app.utils.audit import record_audit
from app.utils.crypto import encrypt_api_key
from app.utils.query_helpers import escape_like

logger = logging.getLogger(__name__)

router = APIRouter()


def _visibility_filter(user_id: str, org_id: str | None):
    """MCP servers the person sees: their personal ones, and those of the
    organization they are in and have selected (core/org_scope)."""
    return and_(McpServer.is_active.is_(True), org_scope.visible(McpServer, user_id, org_id))


def _server_out(server: McpServer, tool_count: int = 0, can_manage: bool = True) -> dict:
    out = McpServerOut.model_validate(server).model_dump()
    out["has_auth"] = server.auth_type is not None and server.auth_type != "none"
    out["tool_count"] = tool_count
    out["scope"] = "org" if server.org_id else "personal"
    out["can_manage"] = can_manage
    return out


def _server_detail_out(server: McpServer, tool_count: int = 0, can_manage: bool = True) -> dict:
    out = McpServerDetailOut.model_validate(server).model_dump()
    out["header_names"] = mcp_headers.header_names(server)
    out["has_auth"] = server.auth_type is not None and server.auth_type != "none"
    out["tool_count"] = tool_count
    out["scope"] = "org" if server.org_id else "personal"
    out["can_manage"] = can_manage
    return out


async def _managed_server(server_id: str, user: User, db: AsyncSession) -> McpServer:
    """An MCP server the person may change: their personal one, or the
    organization's as its owner or an admin — not whoever added it."""
    server = await _get_owned_server(server_id, user, db)
    if not await org_scope.can_manage(db, user.id, server):
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "ORG_ADMIN_REQUIRED",
            "message": "Only the organization's owner or an admin can change its MCP servers"})
    return server


async def _name_taken(db: AsyncSession, name: str, user_id: str, org_id: str | None,
                      exclude: str | None = None) -> bool:
    """Whether a server in use in that space (a person's own, an
    organization's) already has *name*."""
    space = McpServer.org_id == org_id if org_id else and_(McpServer.user_id == user_id, McpServer.org_id.is_(None))
    query = select(McpServer.id).where(McpServer.name == name, McpServer.is_active.is_(True), space)
    if exclude:
        query = query.where(McpServer.id != exclude)
    return (await db.execute(query.limit(1))).scalar_one_or_none() is not None


async def _free_handle(db: AsyncSession) -> str:
    for _ in range(10):
        handle = new_handle()
        if not (await db.execute(select(McpServer.id).where(McpServer.handle == handle))).scalar_one_or_none():
            return handle
    raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, {"code": "TRY_AGAIN", "message": "Please try again"})


def _name_exists(name: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, {
        "code": "NAME_EXISTS", "message": f"An MCP server named '{name}' already exists here"})


@router.get("", summary="List MCP servers")
async def list_mcp_servers(
    search: str | None = Query(default=None, max_length=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    org_data = await get_active_org(current_user, db)
    org_id = org_scope.seen_org(org_data)  # not a viewer
    base_filter = _visibility_filter(current_user.id, org_id)

    query = (
        select(
            McpServer,
            func.count(McpServerTool.id).label("tool_count"),
        )
        .outerjoin(McpServerTool, and_(
            McpServerTool.server_id == McpServer.id,
            McpServerTool.is_enabled.is_(True),
            McpServerTool.state == "approved",
        ))
        .where(base_filter)
        .group_by(McpServer.id)
        .order_by(McpServer.created_at.desc())
        .limit(100)
    )

    if search:
        query = query.where(McpServer.name.ilike(f"%{escape_like(search)}%"))

    result = await db.execute(query)
    rows = result.all()

    manages_org = bool(org_data) and org_data[0].role in org_scope.MANAGERS
    data = [_server_out(row[0], row[1], manages_org if row[0].org_id else row[0].user_id == current_user.id)
            for row in rows]
    return {"status": "success", "data": data}


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create MCP server")
async def create_mcp_server(
    body: McpServerCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if current_user.tier == "free":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="MCP servers require a Pro or Business plan.",
        )

    await check_rate_limit(f"rl:mcp_create:{current_user.id}", limit=10, window_seconds=3600)

    # Check tier limit
    tier_limit = MCP_SERVER_LIMITS.get(current_user.tier, 3)
    count_result = await db.execute(
        select(func.count()).select_from(McpServer).where(
            and_(McpServer.user_id == current_user.id, McpServer.is_active.is_(True))
        )
    )
    current_count = count_result.scalar() or 0
    if current_count >= tier_limit:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "LIMIT_REACHED",
                "message": f"MCP server limit reached ({tier_limit} for {current_user.tier} tier)",
            },
        )

    # SSRF check on URL
    try:
        await check_ssrf(body.url)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_URL", "message": str(exc)},
        ) from exc

    # Org assignment
    org_id = None
    if body.org_server:
        org_data = await get_active_org(current_user, db)
        if not org_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "NOT_IN_ORG", "message": "You are not in an organization"},
            )
        _, org = org_data
        # The organization's servers are its owner's and admins' to add (core/org_scope).
        if not await org_scope.can_share_with_org(db, current_user.id, org.id):
            raise HTTPException(status.HTTP_403_FORBIDDEN, {
                "code": "ORG_ADMIN_REQUIRED",
                "message": "Only the organization's owner or an admin can add its MCP servers"})
        org_id = org.id
    if await _name_taken(db, body.name, current_user.id, org_id):
        raise _name_exists(body.name)

    # Its secrets (auth, and its own headers — they often carry a key) are encrypted.
    encrypted_auth = None
    if body.auth_config and body.auth_type and body.auth_type != "none":
        encrypted_auth = encrypt_api_key(json.dumps(body.auth_config))

    server = McpServer(
        user_id=current_user.id,
        org_id=org_id,
        name=body.name,
        url=body.url,
        handle=await _free_handle(db),
        transport=body.transport,
        auth_type=body.auth_type,
        auth_config_encrypted=encrypted_auth,
        headers_encrypted=mcp_headers.encrypt_headers(body.headers),
    )
    db.add(server)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise _name_exists(body.name)
    await db.refresh(server)
    return {"status": "success", "data": _server_out(server)}


@router.get("/{server_id}", summary="Get MCP server details with tools")
async def get_mcp_server(
    server_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    server = await _get_owned_server(server_id, current_user, db)

    tools_result = await db.execute(
        select(McpServerTool)
        .where(McpServerTool.server_id == server.id)
        .order_by(McpServerTool.name)
        .limit(200)
    )
    tools_list = tools_result.scalars().all()
    tools = [_tool_out(t) for t in tools_list]

    out = _server_detail_out(server, len(tools_list), await org_scope.can_manage(db, current_user.id, server))
    out["tools"] = tools
    return {"status": "success", "data": out}


@router.patch("/{server_id}", summary="Update MCP server")
async def update_mcp_server(
    server_id: str,
    body: McpServerUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await check_rate_limit(f"rl:mcp_update:{current_user.id}", limit=20, window_seconds=60)

    server = await _managed_server(server_id, current_user, db)

    updates = body.model_dump(exclude_unset=True)

    if not updates:
        return {"status": "success", "data": _server_out(server)}

    # Check name uniqueness if name is changing
    if "name" in updates and updates["name"] != server.name:
        if await _name_taken(db, updates["name"], server.user_id, server.org_id, exclude=server.id):
            raise _name_exists(updates["name"])

    # SSRF check if URL changed
    if "url" in updates:
        try:
            await check_ssrf(updates["url"])
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_URL", "message": str(exc)},
            ) from exc

    # Encrypt auth_config if provided
    if "auth_config" in updates and updates["auth_config"]:
        auth_type = updates.get("auth_type", server.auth_type)
        if auth_type and auth_type != "none":
            updates["auth_config_encrypted"] = encrypt_api_key(json.dumps(updates.pop("auth_config")))
        else:
            updates.pop("auth_config", None)
    else:
        updates.pop("auth_config", None)

    if "headers" in updates:
        updates["headers_encrypted"] = mcp_headers.encrypt_headers(updates.pop("headers") or {})
    # A new address may speak something else: found out again.
    if "url" in updates and updates["url"] != server.url and "transport" not in updates:
        updates["transport"] = "auto"
    _ALLOWED_UPDATE_FIELDS = {"name", "url", "transport", "auth_type", "auth_config_encrypted", "headers_encrypted"}
    for field, value in updates.items():
        if field not in _ALLOWED_UPDATE_FIELDS:
            continue
        setattr(server, field, value)

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise _name_exists(updates.get("name", server.name))
    await db.refresh(server)
    return {"status": "success", "data": _server_out(server)}


@router.delete("/{server_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete MCP server (soft delete)")
async def delete_mcp_server(
    server_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await check_rate_limit(f"rl:mcp_delete:{current_user.id}", limit=5, window_seconds=60)

    server = await _managed_server(server_id, current_user, db)

    server.is_active = False
    await db.commit()


@router.post("/{server_id}/discover", summary="Discover tools from MCP server")
async def discover_tools(
    server_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await check_rate_limit(f"rl:mcp_discover:{current_user.id}", limit=5, window_seconds=60)

    server = await _managed_server(server_id, current_user, db)
    report = await discovery.discover(db, server)
    return {"status": "success", "data": McpDiscoverResponse(**report.__dict__).model_dump()}


@router.post("/{server_id}/test", summary="Test MCP server connectivity")
async def test_mcp_server(
    server_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await check_rate_limit(f"rl:mcp_test:{current_user.id}", limit=10, window_seconds=60)

    server = await _get_owned_server(server_id, current_user, db)
    try:
        tools, transport, version = await discovery.list_remote(
            server.url, await mcp_headers.build_async(server), server.transport, timeout=30.0)
    except McpConnectError as exc:
        logger.warning("mcp_test_failed server=%s reason=%s", server_id, exc.reason)
        return {"status": "success", "data": {"connected": False, "reason": exc.reason, "error": exc.message}}
    except TimeoutError:
        return {"status": "success", "data": {"connected": False, "reason": "timeout",
                                              "error": "The server didn't answer in time"}}
    return {
        "status": "success",
        "data": {
            "connected": True,
            "transport": transport,
            "protocol_version": version,
            "tools_count": len(tools),
            "tool_names": [t.name for t in tools[:50]],
        },
    }


@router.patch("/{server_id}/tools/{tool_id}", summary="Turn an MCP tool on (approving it) or off; ask before running")
async def toggle_mcp_tool(
    server_id: str,
    tool_id: str,
    body: McpToolToggle,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await check_rate_limit(f"rl:mcp_toggle_tool:{current_user.id}", limit=30, window_seconds=60)

    server = await _managed_server(server_id, current_user, db)

    tool = (await db.execute(
        select(McpServerTool).where(McpServerTool.id == tool_id, McpServerTool.server_id == server.id)
        .with_for_update())).scalar_one_or_none()
    if not tool:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TOOL_NOT_FOUND", "message": "MCP tool not found"},
        )

    if body.is_enabled is True:
        if tool.state == "gone":
            raise HTTPException(status.HTTP_409_CONFLICT, {
                "code": "TOOL_GONE", "message": "The server no longer offers this tool"})
        if tool.state != "approved" or tool.approved_hash != tool.current_hash:
            # Turning it on approves what it is now: the description and
            # parameters the person was shown (docs/MCP_SERVERS_PLAN.md §7.3).
            await record_audit(db, current_user.id, "mcp_tool.approved", request=request,
                               details=f"server={server.id} tool={tool.name!r} was={tool.state} "
                                       f"hash={tool.current_hash} flags={[f['code'] for f in tool.flags or []]}")
            tool.state, tool.approved_hash = "approved", tool.current_hash
        tool.is_enabled = True
    elif body.is_enabled is False:
        tool.is_enabled = False
    if body.ask_before is not None:
        if body.ask_before is False:
            await record_audit(db, current_user.id, "mcp_tool.runs_without_asking", request=request,
                               details=f"server={server.id} tool={tool.name!r}")
        tool.ask_before = body.ask_before
    await db.commit()
    await db.refresh(tool)
    return {"status": "success", "data": _tool_out(tool)}


def _tool_out(tool: McpServerTool) -> dict:
    out = McpServerToolOut.model_validate(tool).model_dump()
    out["risk"] = mcp_trust.risk(tool.annotations)
    return out


async def _get_owned_server(server_id: str, user: User, db: AsyncSession) -> McpServer:
    """Fetch an MCP server the user has access to."""
    org_id = org_scope.seen_org(await get_active_org(user, db))  # not a viewer
    base_filter = _visibility_filter(user.id, org_id)

    result = await db.execute(
        select(McpServer).where(and_(McpServer.id == server_id, base_filter))
    )
    server = result.scalar_one_or_none()
    if not server:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "MCP_SERVER_NOT_FOUND", "message": "MCP server not found"},
        )
    return server
