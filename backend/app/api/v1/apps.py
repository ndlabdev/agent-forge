"""The Apps page (docs/CONNECTIONS_PLAN.md CN1): the apps of the checked
directory (tools/mcp/directory.yaml) and the space's connections to them.

A connection is an MCP server added from its directory entry (app_key set):
signing in, its tools, their approval and health are the MCP servers' own
(api/v1/mcp_servers.py). This adds the catalogue view and connecting in a
click — the server created, then signed in to (OAuth) or its tools listed.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_active_org, get_current_user
from app.api.v1 import mcp_servers as mcp_api
from app.core import org_scope
from app.core.database import get_db
from app.core.rate_limit import check_rate_limit
from app.models.mcp_server import McpServer, McpServerTool
from app.models.user import User
from app.schemas.mcp_server import McpServerCreate
from app.tools.mcp import discovery
from app.tools.mcp import oauth as mcp_oauth
from app.tools.mcp import usage as mcp_usage
from app.tools.mcp.directory import entries, entry

logger = logging.getLogger(__name__)
router = APIRouter()


class AppConnect(BaseModel):
    # The organization's connection (its owner or an admin), for all its agents.
    org: bool = False


def available(app: dict) -> bool:
    """Whether someone can connect it now: an app whose server takes only
    clients set up by hand needs Heedpilot's own (MCP_OAUTH_CLIENTS)."""
    return app["client"] != "preregistered" or mcp_oauth.preregistered_client(app["key"]) is not None


@router.get("", summary="Apps to connect, and this space's connections to them")
async def list_apps(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    org_data = await get_active_org(current_user, db)
    org_id = org_scope.seen_org(org_data)
    manages_org = bool(org_data) and org_data[0].role in org_scope.MANAGERS
    rows = (await db.execute(
        select(McpServer, *mcp_api._COUNTS, mcp_usage.used_by_column().label("used_by"))
        .outerjoin(McpServerTool, McpServerTool.server_id == McpServer.id)
        .where(mcp_api._visibility_filter(current_user.id, org_id), McpServer.app_key.is_not(None))
        .group_by(McpServer.id)
        .order_by(McpServer.created_at)
        .limit(200)
    )).all()
    signer_ids = {r[0].oauth_signed_in_by for r in rows if r[0].oauth_signed_in_by}
    names = dict((await db.execute(select(User.id, User.name).where(User.id.in_(signer_ids)))).all()) if signer_ids else {}
    by_app: dict[str, list[dict]] = {}
    for row in rows:
        server = row[0]
        out = mcp_api._server_out(server, {n: getattr(row, n) for n in mcp_api._COUNT_NAMES},
                                  manages_org if server.org_id else server.user_id == current_user.id)
        out["used_by"] = row.used_by or 0
        out["signed_in_by_name"] = names.get(server.oauth_signed_in_by)
        by_app.setdefault(server.app_key, []).append(out)

    # Who may connect: a paid plan of their own, or the organization's as its owner or an admin.
    personal_ok = (current_user.tier or "free") != "free"
    org_ok = bool(org_data) and org_data[1].tier != "free" and manages_org
    data = [{**app, "available": available(app), "connections": by_app.get(app["key"], [])} for app in entries()]
    return {"status": "success", "data": {
        "apps": data,
        "can_connect": {"personal": personal_ok, "org": org_ok, "org_name": org_data[1].name if org_data else None},
    }}


@router.post("/{key}/connect", summary="Connect an app: added, then signed in to (or its tools listed)")
async def connect_app(
    key: str,
    body: AppConnect,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The space's connection to the app — the one it has (to sign in to
    again) or a new one. → {server, authorization_url}: an app that signs in
    with OAuth sends the person to ``authorization_url``; one that doesn't
    has its tools listed already (to turn on: POST /mcp-servers/{id}/tools/apply)."""
    app = entry(key)
    if app is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "APP_NOT_FOUND", "message": "No such app"})
    if not available(app):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {
            "code": "APP_NOT_SET_UP",
            "message": f"Heedpilot isn't set up to connect to {app['name']} yet — an administrator adds it first"})
    await check_rate_limit(f"rl:apps_connect:{current_user.id}", limit=10, window_seconds=60)

    org_id = None
    if body.org:
        org_data = await get_active_org(current_user, db)
        org_id = org_data[1].id if org_data else None
    space = (McpServer.org_id == org_id) if org_id else (McpServer.user_id == current_user.id) & McpServer.org_id.is_(None)
    server = (await db.execute(select(McpServer).where(
        McpServer.app_key == key, McpServer.is_active.is_(True), space).limit(1))).scalar_one_or_none()

    if server is None:
        name = app["name"]
        if await mcp_api._name_taken(db, name, current_user.id, org_id):
            name = f"{app['name']} (app)"
        created = await mcp_api.create_mcp_server(
            McpServerCreate(name=name, url=app["url"], auth_type="oauth" if app["auth"] == "oauth" else None,
                            org_server=body.org),
            request, current_user, db)
        server = (await db.execute(select(McpServer).where(McpServer.id == created["data"]["id"]))).scalar_one()
        server.app_key = key
        await db.commit()
    else:
        server = await mcp_api._managed_server(server.id, current_user, db)
        await mcp_api._require_server_plan(db, server, current_user)

    authorization_url = None
    if app["auth"] == "oauth":
        try:
            authorization_url = await mcp_oauth.start(db, server, current_user.id)
        except mcp_oauth.OAuthError as exc:
            logger.info("app_connect_oauth_failed app=%s code=%s", key, exc.code)
            raise mcp_api._oauth_failed(exc) from exc
    else:
        await discovery.discover(db, server)
    await db.refresh(server)
    return {"status": "success", "data": {
        "server": mcp_api._server_out(server, await mcp_api._counts(db, server.id)),
        "authorization_url": authorization_url,
    }}
