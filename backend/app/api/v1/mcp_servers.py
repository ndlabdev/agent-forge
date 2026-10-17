"""MCP Server CRUD, discovery, and test endpoints."""

import base64
import json
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_active_org, get_current_user
from app.core import org_scope
from app.core.database import get_db
from app.core.providers.errors import sanitize_error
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
from app.tools.mcp_client import McpClient
from app.utils.crypto import decrypt_api_key_async, encrypt_api_key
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


async def _decrypt_auth_headers(server: McpServer) -> dict[str, str]:
    """Build auth headers from server config."""
    headers = dict(server.headers or {})

    if not server.auth_config_encrypted or not server.auth_type or server.auth_type == "none":
        return headers

    try:
        auth_config = json.loads(await decrypt_api_key_async(server.auth_config_encrypted))
    except Exception:
        logger.warning("Failed to decrypt auth_config for mcp_server=%s", server.id, exc_info=True)
        return headers

    if server.auth_type == "bearer":
        token = auth_config.get("token", "")
        if token:
            headers["Authorization"] = f"Bearer {token}"
    elif server.auth_type == "api_key":
        header_name = auth_config.get("header_name", "X-API-Key")
        key_value = auth_config.get("key", "")
        if key_value:
            headers[header_name] = key_value
    elif server.auth_type == "basic":
        username = auth_config.get("username", "")
        password = auth_config.get("password", "")
        credentials = base64.b64encode(f"{username}:{password}".encode()).decode()
        headers["Authorization"] = f"Basic {credentials}"

    return headers


@router.get("", summary="List MCP servers")
async def list_mcp_servers(
    search: str | None = Query(default=None, max_length=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    org_data = await get_active_org(current_user, db)
    org_id = org_data[1].id if org_data else None
    base_filter = _visibility_filter(current_user.id, org_id)

    query = (
        select(
            McpServer,
            func.count(McpServerTool.id).label("tool_count"),
        )
        .outerjoin(McpServerTool, and_(
            McpServerTool.server_id == McpServer.id,
            McpServerTool.is_enabled.is_(True),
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

    # Check unique name per user
    existing = await db.execute(
        select(McpServer.id).where(
            and_(
                McpServer.user_id == current_user.id,
                McpServer.name == body.name,
                McpServer.is_active.is_(True),
            )
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "NAME_EXISTS", "message": f"You already have an MCP server named '{body.name}'"},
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

    # Encrypt auth secrets
    encrypted_auth = None
    if body.auth_config and body.auth_type and body.auth_type != "none":
        encrypted_auth = encrypt_api_key(json.dumps(body.auth_config))

    server = McpServer(
        user_id=current_user.id,
        org_id=org_id,
        name=body.name,
        url=body.url,
        transport=body.transport,
        auth_type=body.auth_type,
        auth_config_encrypted=encrypted_auth,
        headers=body.headers,
    )
    db.add(server)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "NAME_EXISTS", "message": "An MCP server with this name already exists"},
        )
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
    tools = [McpServerToolOut.model_validate(t).model_dump() for t in tools_list]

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
        name_check = await db.execute(
            select(McpServer.id).where(
                and_(
                    McpServer.user_id == current_user.id,
                    McpServer.name == updates["name"],
                    McpServer.is_active.is_(True),
                    McpServer.id != server.id,
                )
            )
        )
        if name_check.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "NAME_EXISTS", "message": f"You already have an MCP server named '{updates['name']}'"},
            )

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

    _ALLOWED_UPDATE_FIELDS = {"name", "url", "transport", "auth_type", "auth_config_encrypted", "headers"}
    for field, value in updates.items():
        if field not in _ALLOWED_UPDATE_FIELDS:
            continue
        setattr(server, field, value)

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "NAME_EXISTS", "message": "An MCP server with this name already exists"},
        )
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
    auth_headers = await _decrypt_auth_headers(server)

    errors: list[str] = []
    tools_found = 0
    tools_added = 0
    tools_removed = 0

    try:
        client = McpClient(url=server.url, transport=server.transport, auth_headers=auth_headers)
        await client.initialize()
        remote_tools = await client.list_tools()
        tools_found = len(remote_tools)

        existing_result = await db.execute(
            select(McpServerTool).where(McpServerTool.server_id == server.id)
        )
        existing_tools = {t.name: t for t in existing_result.scalars().all()}
        remote_names = set()

        for rt in remote_tools:
            name = rt.get("name", "")
            if not name:
                continue
            remote_names.add(name)

            if name in existing_tools:
                et = existing_tools[name]
                et.description = rt.get("description")
                et.input_schema = rt.get("inputSchema", {})
            else:
                new_tool = McpServerTool(
                    server_id=server.id,
                    name=name,
                    description=rt.get("description"),
                    input_schema=rt.get("inputSchema", {}),
                )
                db.add(new_tool)
                tools_added += 1

        for name, et in existing_tools.items():
            if name not in remote_names:
                await db.delete(et)
                tools_removed += 1

        server.last_discovered_at = datetime.now(timezone.utc)
        server.last_error = None
        await db.commit()

    except Exception as exc:
        sanitized = sanitize_error(exc, is_byok=False)
        errors.append(sanitized)
        # Persist the sanitized message — raw str(exc) can leak internal
        # hostnames, queries, or SDK details. See PRODUCTION_AUDIT SEC-H6.
        server.last_error = sanitized[:500]
        await db.commit()
        logger.warning("mcp_discover_failed server=%s user=%s: %s", server_id, current_user.id, exc)

    return {
        "status": "success",
        "data": McpDiscoverResponse(
            tools_found=tools_found,
            tools_added=tools_added,
            tools_removed=tools_removed,
            errors=errors,
        ).model_dump(),
    }


@router.post("/{server_id}/test", summary="Test MCP server connectivity")
async def test_mcp_server(
    server_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await check_rate_limit(f"rl:mcp_test:{current_user.id}", limit=10, window_seconds=60)

    server = await _get_owned_server(server_id, current_user, db)
    auth_headers = await _decrypt_auth_headers(server)

    try:
        client = McpClient(url=server.url, transport=server.transport, auth_headers=auth_headers)
        capabilities = await client.initialize()
        tools = await client.list_tools()

        return {
            "status": "success",
            "data": {
                "connected": True,
                "capabilities": capabilities,
                "tools_count": len(tools),
                "tool_names": [t.get("name", "") for t in tools[:50]],
            },
        }
    except Exception as exc:
        logger.warning("mcp_test_failed server=%s user=%s: %s", server_id, current_user.id, exc)
        return {
            "status": "success",
            "data": {
                "connected": False,
                "error": sanitize_error(exc, is_byok=False),
            },
        }


@router.patch("/{server_id}/tools/{tool_id}", summary="Set MCP tool enabled/disabled")
async def toggle_mcp_tool(
    server_id: str,
    tool_id: str,
    body: McpToolToggle,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await check_rate_limit(f"rl:mcp_toggle_tool:{current_user.id}", limit=30, window_seconds=60)

    server = await _managed_server(server_id, current_user, db)

    result = await db.execute(
        select(McpServerTool).where(
            McpServerTool.id == tool_id,
            McpServerTool.server_id == server.id,
        )
    )
    tool = result.scalar_one_or_none()
    if not tool:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TOOL_NOT_FOUND", "message": "MCP tool not found"},
        )

    tool.is_enabled = body.is_enabled
    await db.commit()
    await db.refresh(tool)

    return {"status": "success", "data": McpServerToolOut.model_validate(tool).model_dump()}


async def _get_owned_server(server_id: str, user: User, db: AsyncSession) -> McpServer:
    """Fetch an MCP server the user has access to."""
    org_data = await get_active_org(user, db)
    org_id = org_data[1].id if org_data else None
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
