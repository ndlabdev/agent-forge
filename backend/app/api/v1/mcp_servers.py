"""MCP Server CRUD, discovery, and test endpoints."""

import asyncio
import json
import logging
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse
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
    McpOAuthFinish,
    McpProbeRequest,
    McpServerCreate,
    McpServerDetailOut,
    McpServerOut,
    McpServerToolOut,
    McpServerUpdate,
    McpToolChoices,
    McpToolToggle,
)
from app.tools._ssrf import check_ssrf
from app.tools.mcp import discovery
from app.tools.mcp import headers as mcp_headers
from app.tools.mcp import health as mcp_health
from app.tools.mcp import oauth as mcp_oauth
from app.tools.mcp import usage as mcp_usage
from app.tools.mcp import trust as mcp_trust
from app.tools.mcp.connection import McpConnectError
from app.tools.mcp.naming import is_mcp_name, new_handle
from app.utils.audit import record_audit
from app.utils.crypto import encrypt_api_key
from app.utils.query_helpers import escape_like

logger = logging.getLogger(__name__)

router = APIRouter()

PROBE_TIMEOUT = 30.0
# How much of the tools' parameters a probe sends back (bytes of JSON), and
# of each description (its flags are found on all of it): the answer stays
# a couple of MB at most.
PROBE_SCHEMA_BUDGET = 1_000_000
PROBE_DESCRIPTION = 4_000


def _visibility_filter(user_id: str, org_id: str | None):
    """MCP servers the person sees: their personal ones, and those of the
    organization they are in and have selected (core/org_scope)."""
    return and_(McpServer.is_active.is_(True), org_scope.visible(McpServer, user_id, org_id))


_ON = and_(McpServerTool.state == "approved", McpServerTool.is_enabled.is_(True))
# Each server's tools, counted (one grouped query for a whole list).
_COUNTS = (
    func.count(McpServerTool.id).filter(McpServerTool.state != "gone").label("tools_total"),
    func.count(McpServerTool.id).filter(_ON).label("tool_count"),
    func.count(McpServerTool.id).filter(_ON, McpServerTool.ask_before.is_(True)).label("tools_asking"),
    func.count(McpServerTool.id).filter(McpServerTool.state == "new").label("tools_new"),
    func.count(McpServerTool.id).filter(McpServerTool.state == "changed",
                                        McpServerTool.is_enabled.is_(True)).label("tools_changed"),
)
_COUNT_NAMES = ("tools_total", "tool_count", "tools_asking", "tools_new", "tools_changed")


async def _counts(db: AsyncSession, server_id: str) -> dict[str, int]:
    row = (await db.execute(select(*_COUNTS).where(McpServerTool.server_id == server_id))).one()
    return {name: getattr(row, name) or 0 for name in _COUNT_NAMES}


def _fill(out: dict, server: McpServer, counts: dict[str, int] | None, can_manage: bool) -> dict:
    counts = counts or {}
    out.update({name: counts.get(name, 0) for name in _COUNT_NAMES})
    out["status"] = mcp_health.status(server, counts.get("tools_changed", 0))
    out["has_auth"] = server.auth_type is not None and server.auth_type != "none"
    out["scope"] = "org" if server.org_id else "personal"
    out["can_manage"] = can_manage
    return out


def _server_out(server: McpServer, counts: dict[str, int] | None = None, can_manage: bool = True) -> dict:
    return _fill(McpServerOut.model_validate(server).model_dump(), server, counts, can_manage)


def _server_detail_out(server: McpServer, counts: dict[str, int] | None = None, can_manage: bool = True,
                       signed_in_by: str | None = None) -> dict:
    out = McpServerDetailOut.model_validate(server).model_dump()
    out["header_names"] = mcp_headers.header_names(server)
    # Which secret a header (or the sign-in: "auth") takes its value from — names only.
    out["secret_refs"] = mcp_headers.references(server)
    out["oauth_signed_in_by_name"] = signed_in_by
    return _fill(out, server, counts, can_manage)


async def _signer(db: AsyncSession, server: McpServer) -> str | None:
    if not server.oauth_signed_in_by:
        return None
    return (await db.execute(select(User.name).where(User.id == server.oauth_signed_in_by))).scalar_one_or_none()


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



async def _note(db: AsyncSession, server: McpServer, user_id: str, event: str, summary: str, **meta) -> None:
    """A change to an MCP server or its tools, on the Activity page of its
    space. Never its address's secrets: its name only."""
    from app.utils.activity import record_activity
    await record_activity(db, org_id=server.org_id, actor_id=user_id, event_type=event, target_type="mcp_server",
                          target_id=server.id, target_name=server.name, summary=summary, metadata=meta or None)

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
        select(McpServer, *_COUNTS, mcp_usage.used_by_column().label("used_by"))
        .outerjoin(McpServerTool, McpServerTool.server_id == McpServer.id)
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
    data = [{**_server_out(row[0], {name: getattr(row, name) for name in _COUNT_NAMES},
                           manages_org if row[0].org_id else row[0].user_id == current_user.id),
             "used_by": row.used_by or 0}
            for row in rows]
    return {"status": "success", "data": data}


def _require_plan(tier: str | None, org: bool = False) -> None:
    if (tier or "free") == "free":
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "PLAN_REQUIRED",
            "message": ("The organization's plan doesn't include MCP servers — they come with Pro or Business"
                        if org else "MCP servers come with a Pro or Business plan")})


async def _require_paid(db: AsyncSession, user: User) -> None:
    """MCP servers for the person's own agents (their plan) or, as its owner
    or an admin, for their organization's (its plan)."""
    if user.tier != "free":
        return
    org_data = await get_active_org(user, db)
    if org_data and org_data[1].tier != "free" and await org_scope.can_share_with_org(db, user.id, org_data[1].id):
        return
    _require_plan(user.tier)


async def _require_server_plan(db: AsyncSession, server: McpServer, user: User) -> None:
    if server.org_id:
        from app.models.organization import Organization
        _require_plan((await db.execute(select(Organization.tier).where(
            Organization.id == server.org_id))).scalar_one_or_none(), True)
    else:
        _require_plan(user.tier)


async def _probe_headers(body: McpProbeRequest, user: User, db: AsyncSession) -> dict[str, str]:
    """The headers the server will get, secrets filled in from the scope it
    will have (yours, or the organization's for its owner or an admin)."""
    from types import SimpleNamespace
    org_id = None
    if body.org_server:
        org_data = await get_active_org(user, db)
        if org_data and await org_scope.can_share_with_org(db, user.id, org_data[1].id):
            org_id = org_data[1].id
    names = mcp_headers.secret_names([*body.headers.values(), *(body.auth_config or {}).values()])
    own, config = dict(body.headers), dict(body.auth_config or {})
    if names:
        found = await mcp_headers.secrets_of(SimpleNamespace(id="probe", user_id=user.id, org_id=org_id), names)
        own = {k: mcp_headers.fill(v, found) for k, v in own.items()}
        config = {k: mcp_headers.fill(v, found) for k, v in config.items()}
    return mcp_headers.compose(own, body.auth_type, config)


async def _sign_in_kind(url: str) -> str:
    """How a server that refused us wants to be signed in to: "oauth" (it
    publishes OAuth metadata) or "token"."""
    try:
        return "oauth" if await mcp_oauth.discover(url) else "token"
    except mcp_oauth.OAuthError:
        return "token"


@router.post("/probe", summary="Check an MCP server before adding it: what it speaks, its tools (saves nothing)")
async def probe_mcp_server(
    body: McpProbeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The add form's "Check server" (docs/MCP_SERVERS_PLAN.md §8.3). Each
    tool comes with the hash of its definition: turning it on as the server
    is added (``tools_on``) holds only if the server still says the same."""
    await _require_paid(db, current_user)
    await check_rate_limit(f"rl:mcp_probe:{current_user.id}", limit=10, window_seconds=60)
    try:
        await check_ssrf(body.url)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"code": "INVALID_URL", "message": str(exc)}) from exc
    started = time.monotonic()
    try:
        headers = await _probe_headers(body, current_user, db)
        remote = await discovery.list_remote(body.url, headers, None, timeout=PROBE_TIMEOUT)
    except McpConnectError as exc:
        logger.info("mcp_probe_failed user=%s reason=%s", current_user.id, exc.reason)
        data: dict = {"connected": False, "reason": exc.reason, "error": exc.message}
        if exc.reason == "auth":
            data["sign_in"] = await _sign_in_kind(body.url)
        return {"status": "success", "data": data}
    except TimeoutError:
        return {"status": "success", "data": {"connected": False, "reason": "timeout",
                                              "error": f"The server didn't answer in {PROBE_TIMEOUT:.0f} s"}}
    defs = discovery.definitions(remote.tools)
    names = set(defs)
    tools, size = [], 0
    for d in defs.values():
        description = d["description"]
        if len(description) > PROBE_DESCRIPTION:
            description = description[:PROBE_DESCRIPTION] + f"… ({len(d['description']) - PROBE_DESCRIPTION:,} more characters)"
        tool = {"name": d["name"], "title": d["title"], "description": description,
                "annotations": d["annotations"], "risk": mcp_trust.risk(d["annotations"]),
                "flags": mcp_trust.flags(d, names), "hash": mcp_trust.definition_hash(d)}
        # Parameters as long as the answer stays small; the rest are seen once it is added.
        schema_size = len(json.dumps(d["input_schema"]))
        if size + schema_size <= PROBE_SCHEMA_BUDGET:
            tool["input_schema"], size = d["input_schema"], size + schema_size
        tools.append(tool)
    return {"status": "success", "data": {
        "connected": True, "transport": remote.transport, "protocol_version": remote.protocol_version,
        "server_name": remote.server_name, "elapsed_ms": int((time.monotonic() - started) * 1000),
        "tools_count": len(tools), "tools": tools,
    }}


@router.get("/directory", summary="MCP servers we checked ourselves, to add in a click")
async def mcp_directory(current_user: User = Depends(get_current_user)) -> dict:
    """tools/mcp/directory.yaml: each connected to by us, its URL as its maker documents it."""
    from app.api.v1.apps import available
    from app.tools.mcp.directory import entries
    # An app whose server takes only hand-made clients is listed as not set up until Heedpilot has its own.
    return {"status": "success", "data": [{**e, "available": available(e)} for e in entries()]}


@router.get("/oauth/client.json", include_in_schema=False)
async def oauth_client_document() -> JSONResponse:
    """Heedpilot's OAuth Client ID Metadata Document: an authorization server
    that takes them fetches it to know who is signing in (public)."""
    if not mcp_oauth.client_document_url():
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "NOT_FOUND", "message": "Not found"})
    return JSONResponse(mcp_oauth.client_document(), headers={"Cache-Control": "public, max-age=3600"})


def _oauth_failed(exc: mcp_oauth.OAuthError) -> HTTPException:
    return HTTPException(status.HTTP_400_BAD_REQUEST, {"code": f"OAUTH_{exc.code.upper()}", "message": exc.message})


@router.post("/oauth/finish", summary="Finish signing in to an MCP server (back from its sign-in page)")
async def oauth_finish(
    body: McpOAuthFinish,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The state must be one this person started, unused and recent; the
    issuer the one it went to (tools/mcp/oauth.finish). Then its tools are
    checked."""
    await check_rate_limit(f"rl:mcp_oauth:{current_user.id}", limit=10, window_seconds=60)
    try:
        server = await mcp_oauth.finish(db, current_user.id, body.state, body.code, body.iss)
    except mcp_oauth.OAuthError as exc:
        logger.info("mcp_oauth_finish_failed user=%s code=%s", current_user.id, exc.code)
        raise _oauth_failed(exc) from exc
    await record_audit(db, current_user.id, "mcp_server.signed_in", request=request,
                       details=f"server={server.id} issuer={server.oauth_issuer}")
    await _note(db, server, current_user.id, "mcp.signed_in", f"signed in to MCP server {server.name}")
    await db.commit()
    report = await discovery.discover(db, server)
    await db.refresh(server)
    out = _server_detail_out(server, await _counts(db, server.id), True, current_user.name)
    out["discover"] = McpDiscoverResponse(**report.__dict__).model_dump()
    return {"status": "success", "data": out}


@router.get("/tool-status", summary="Why agent tools from MCP servers are unavailable")
async def mcp_tool_status(
    names: list[str] = Query(default=[], max_length=50),
    org_id: str | None = Query(default=None, max_length=50, description=(
        "The organization of the agent being edited (you must be in it). Default: the one selected in the app.")),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """For an agent's tool list (docs/MCP_SERVERS_PLAN.md §8.5): each MCP
    name with its server and what keeps it from runs — off, changed (held
    back), gone (the server dropped it), server_deleted, or unknown (no
    server you can see has it). ok: it runs."""
    org_id = await status_org(db, current_user, org_id)
    return {"status": "success", "data": await mcp_tool_statuses(db, current_user.id, org_id, names)}


async def status_org(db: AsyncSession, user: User, org_id: str | None) -> str | None:
    """The organization a tool list is checked in: the agent's (the person
    must be in it), else the one selected in the app."""
    if org_id:
        if await org_scope.org_role(db, user.id, org_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "ORG_NOT_FOUND", "message": "Organization not found"})
        return org_id
    return org_scope.seen_org(await get_active_org(user, db))


async def mcp_tool_statuses(db: AsyncSession, user_id: str, org_id: str | None, names: list[str]) -> list[dict]:
    wanted = list(dict.fromkeys(n[:64] for n in names if is_mcp_name(n[:64])))
    found: dict[str, dict] = {}
    if wanted:
        rows = (await db.execute(
            select(McpServerTool.call_name, McpServerTool.name, McpServerTool.state, McpServerTool.is_enabled,
                   McpServer.id, McpServer.name.label("server_name"), McpServer.is_active)
            .join(McpServer, McpServer.id == McpServerTool.server_id)
            .where(McpServerTool.call_name.in_(wanted), org_scope.visible(McpServer, user_id, org_id))
        )).all()
        for row in rows:
            if not row.is_active:
                reason = "server_deleted"
            elif row.state in ("gone", "changed"):
                reason = row.state
            elif row.state != "approved" or not row.is_enabled:
                reason = "off"
            else:
                reason = "ok"
            found[row.call_name] = {"name": row.call_name, "tool": row.name, "server_id": row.id,
                                    "server_name": row.server_name, "reason": reason}
    return [found.get(n) or {"name": n, "tool": None, "server_id": None, "server_name": None, "reason": "unknown"}
            for n in wanted]


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create MCP server")
async def create_mcp_server(
    body: McpServerCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await check_rate_limit(f"rl:mcp_create:{current_user.id}", limit=10, window_seconds=3600)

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
    # The plan and the limit are the space's: an organization's for its
    # servers, the person's for their own (docs/PENDING_DECISIONS.md B2).
    tier = org.tier if org_id else current_user.tier
    _require_plan(tier, bool(org_id))
    limit = MCP_SERVER_LIMITS.get(tier, 3)
    space = McpServer.org_id == org_id if org_id else and_(McpServer.user_id == current_user.id,
                                                           McpServer.org_id.is_(None))
    count = (await db.execute(select(func.count()).select_from(McpServer).where(
        McpServer.is_active.is_(True), space))).scalar_one()
    if count >= limit:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "LIMIT_REACHED",
            "message": (f"The organization has {count} MCP servers — the most its {tier} plan allows" if org_id
                        else f"You have {count} MCP servers — the most your {tier} plan allows")})
    if await _name_taken(db, body.name, current_user.id, org_id):
        raise _name_exists(body.name)

    # Its secrets (auth, and its own headers — they often carry a key) are encrypted.
    encrypted_auth = None
    if body.auth_config and body.auth_type and body.auth_type not in ("none", "oauth"):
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
        # An OAuth server is signed in to next (POST /{id}/oauth/start).
        needs_sign_in=body.auth_type == "oauth",
    )
    db.add(server)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise _name_exists(body.name)
    await _note(db, server, current_user.id, "mcp.connected", f"connected MCP server {server.name}")
    await db.commit()
    await db.refresh(server)
    if body.tools_on is None:
        return {"status": "success", "data": _server_out(server)}

    # Its tools now, and the ones the person chose turned on — each only if
    # it is still what they were shown.
    # (A failed discovery found none: every one stays off.)
    report = await discovery.discover(db, server)
    wanted = {t.name: t.hash for t in body.tools_on}
    kept_off: list[str] = []
    if wanted:
        rows = (await db.execute(select(McpServerTool).where(
            McpServerTool.server_id == server.id, McpServerTool.name.in_(list(wanted))))).scalars().all()
        by_name = {row.name: row for row in rows}
        for name, seen in wanted.items():
            row = by_name.get(name)
            if row is None or row.state != "new" or row.current_hash != seen:
                kept_off.append(name)
                continue
            await _approve(db, current_user, request, server, row)
        await db.commit()
    await db.refresh(server)
    out = _server_out(server, await _counts(db, server.id))
    out["discover"] = McpDiscoverResponse(**report.__dict__).model_dump()
    out["tools_kept_off"] = kept_off[:500]
    return {"status": "success", "data": out}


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

    out = _server_detail_out(server, await _counts(db, server.id),
                             await org_scope.can_manage(db, current_user.id, server), await _signer(db, server))
    out["tools"] = tools
    out["used_by"] = await mcp_usage.count_using(db, server)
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
        if auth_type and auth_type not in ("none", "oauth"):
            updates["auth_config_encrypted"] = encrypt_api_key(json.dumps(updates.pop("auth_config")))
        else:
            updates.pop("auth_config", None)
    else:
        updates.pop("auth_config", None)

    keep = updates.pop("headers_keep", None)
    if "headers" in updates or keep is not None:
        headers = updates.pop("headers", None) or {}
        if keep is not None:
            try:
                saved = await asyncio.to_thread(mcp_headers.saved_headers, server)
            except Exception:  # unreadable: build() already leaves them out
                logger.warning("mcp_headers_decrypt_failed server=%s", server.id, exc_info=True)
                saved = {}
            headers = {**{k: v for k, v in saved.items() if k in set(keep)}, **headers}
            if len(headers) > 20:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {
                    "code": "TOO_MANY_HEADERS", "message": "A server can have up to 20 headers"})
        updates["headers_encrypted"] = mcp_headers.encrypt_headers(headers)
    # A new address may speak something else: found out again.
    if "url" in updates and updates["url"] != server.url and "transport" not in updates:
        updates["transport"] = "auto"
    # A sign-in is for one address and one way of signing in: changing either
    # forgets it (an OAuth server is signed in to again).
    new_type = updates.get("auth_type", server.auth_type)
    if (("url" in updates and updates["url"] != server.url) or new_type != server.auth_type) and (
            server.auth_type == "oauth" or new_type == "oauth"):
        server.oauth_token_encrypted = server.oauth_expires_at = None
        server.oauth_signed_in_by = server.oauth_signed_in_at = None
        server.needs_sign_in = new_type == "oauth"
        if new_type == "oauth":
            updates["auth_config_encrypted"] = None
    _ALLOWED_UPDATE_FIELDS = {"name", "url", "transport", "auth_type", "auth_config_encrypted", "headers_encrypted"}
    changed = sorted({"auth_config_encrypted": "auth", "headers_encrypted": "headers"}.get(f, f)
                     for f, v in updates.items() if f in _ALLOWED_UPDATE_FIELDS and getattr(server, f) != v)
    for field, value in updates.items():
        if field not in _ALLOWED_UPDATE_FIELDS:
            continue
        setattr(server, field, value)
    if changed:
        await _note(db, server, current_user.id, "mcp.updated", f"edited MCP server {server.name}", changed=changed)

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise _name_exists(updates.get("name", server.name))
    await db.refresh(server)
    return {"status": "success", "data": _server_out(server, await _counts(db, server.id))}


@router.delete("/{server_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete MCP server (soft delete)")
async def delete_mcp_server(
    server_id: str,
    request: Request,
    detach: bool = Query(False, description="Take its tools out of the agents that have them first"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Agents that have its tools would lose them without a word: refused
    (409, which agents) unless ``detach`` takes the tools out of them first —
    each change kept in the agent's History, their managers told (Q9)."""
    await check_rate_limit(f"rl:mcp_delete:{current_user.id}", limit=5, window_seconds=60)

    server = await _managed_server(server_id, current_user, db)
    in_use = await mcp_usage.count_using(db, server)
    if in_use and not detach:
        from app.core.agent_access import accessible_agents
        seen = await mcp_usage.agents_using(db, server, extra=accessible_agents(current_user.id), limit=20)
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "MCP_SERVER_IN_USE", "agents": in_use,
            "names": [a.name for a in seen],
            "message": f"{in_use} agent{'s use' if in_use > 1 else ' uses'} its tools. Deleting it can take "
                       "them out of those agents first"})
    if in_use > mcp_usage.MAX_DETACH:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "MCP_SERVER_IN_USE", "agents": in_use,
            "message": f"More than {mcp_usage.MAX_DETACH} agents use its tools; turn its tools off instead"})
    detached = await mcp_usage.detach_all(db, server, current_user.id) if in_use else 0
    await record_audit(db, current_user.id, "mcp_server.deleted", request=request,
                       details=f"server={server.id} name={server.name!r} detached={detached}")
    await _note(db, server, current_user.id, "mcp.removed", f"removed MCP server {server.name}",
                **({"agents": detached} if detached else {}))
    server.is_active = False
    # Its sign-in goes with it.
    server.oauth_token_encrypted = None
    await db.commit()
    from app.tools.registry import invalidate_tool_cache
    await invalidate_tool_cache()


@router.get("/{server_id}/usage", summary="Agents that use an MCP server's tools, and how its tools do")
async def mcp_server_usage(
    server_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The agents of its scope that have its tools — by name only those the
    person may use (the rest are a count) — and, per tool, calls, errors and
    the median time over the last 30 days of those agents' runs."""
    from app.core.agent_access import accessible_agents
    server = await _get_owned_server(server_id, current_user, db)
    tools = list((await db.execute(select(McpServerTool).where(McpServerTool.server_id == server.id)
                                   .order_by(McpServerTool.name).limit(500))).scalars())
    names = {t.call_name: t for t in tools}
    everyone = await mcp_usage.agents_using(db, server)
    visible = {a.id for a in await mcp_usage.agents_using(db, server, extra=accessible_agents(current_user.id))}
    stats = await mcp_usage.stats(db, list(names), [a.id for a in everyone])
    agents = [{
        "id": a.id, "name": a.name,
        "tools": [names[t].name for t in a.tools or [] if t in names],
        "asks_before": [names[t].name for t in (a.approval_config or {}).get("tools") or [] if t in names
                        and (a.approval_config or {}).get("enabled")],
    } for a in everyone if a.id in visible]
    used_by = {t.call_name: sum(1 for a in everyone if t.call_name in (a.tools or [])) for t in tools}
    return {"status": "success", "data": {
        "days": mcp_usage.STATS_DAYS,
        "agents": agents,
        "others": len(everyone) - len(agents),
        "tools": [{"id": t.id, "name": t.name, "used_by": used_by[t.call_name],
                   **(stats.get(t.call_name) or {"calls": 0, "errors": 0, "median_ms": None})} for t in tools],
    }}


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
        started = time.monotonic()
        remote = await discovery.list_remote(
            server.url, await mcp_headers.build_async(server), server.transport, timeout=PROBE_TIMEOUT)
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
            "transport": remote.transport,
            "protocol_version": remote.protocol_version,
            "elapsed_ms": int((time.monotonic() - started) * 1000),
            "tools_count": len(remote.tools),
            "tool_names": [t.name for t in remote.tools[:50]],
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
            await _approve(db, current_user, request, server, tool)
        tool.is_enabled = True
    elif body.is_enabled is False and tool.is_enabled:
        tool.is_enabled = False
        await _note(db, server, current_user.id, "mcp.tool_disabled", f"turned off {tool.name} on {server.name}",
                    tool=tool.name)
    if body.ask_before is not None:
        if body.ask_before is False:
            await record_audit(db, current_user.id, "mcp_tool.runs_without_asking", request=request,
                               details=f"server={server.id} tool={tool.name!r}")
        if body.ask_before is False and tool.ask_before is not False:
            await _note(db, server, current_user.id, "mcp.tool_unattended",
                        f"let {tool.name} on {server.name} run without asking", tool=tool.name)
        tool.ask_before = body.ask_before
    await db.commit()
    await db.refresh(tool)
    return {"status": "success", "data": _tool_out(tool)}


@router.post("/{server_id}/tools/apply", summary="Turn several MCP tools on or off at once, as chosen on a list")
async def apply_mcp_tools(
    server_id: str,
    body: McpToolChoices,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The tools of a server just connected, as the person left them on the
    list they were shown (docs/CONNECTIONS_PLAN.md: reads on, writes asking
    first, deletes off — their choice to change). A tool turned on is
    approved only as the definition they saw (its hash); one that changed
    since stays as it was and is listed under ``kept``."""
    await check_rate_limit(f"rl:mcp_apply_tools:{current_user.id}", limit=10, window_seconds=60)
    server = await _managed_server(server_id, current_user, db)
    wanted = {c.id: c for c in body.tools}
    rows = (await db.execute(select(McpServerTool).where(
        McpServerTool.server_id == server.id, McpServerTool.id.in_(list(wanted))).with_for_update())).scalars().all()
    kept: list[str] = []
    unattended: list[str] = []
    for tool in rows:
        choice = wanted[tool.id]
        if choice.on:
            if tool.state == "gone" or tool.current_hash != choice.hash:
                kept.append(tool.name)
                continue
            if tool.state != "approved" or tool.approved_hash != tool.current_hash:
                await _approve(db, current_user, request, server, tool)
            tool.is_enabled = True
            if not choice.ask_before and tool.ask_before is not False:
                unattended.append(tool.name)
            tool.ask_before = choice.ask_before
        elif tool.is_enabled:
            tool.is_enabled = False
    if unattended:
        await record_audit(db, current_user.id, "mcp_tool.runs_without_asking", request=request,
                           details=f"server={server.id} tools={unattended[:20]!r}")
        await _note(db, server, current_user.id, "mcp.tool_unattended",
                    f"let {len(unattended)} tools on {server.name} run without asking", tools=unattended[:20])
    await db.commit()
    tools = (await db.execute(select(McpServerTool).where(McpServerTool.server_id == server.id)
                              .order_by(McpServerTool.name))).scalars().all()
    return {"status": "success", "data": {"tools": [_tool_out(t) for t in tools if t.state != "gone"],
                                          "kept": kept[:300]}}


async def _approve(db: AsyncSession, user: User, request: Request, server: McpServer, tool: McpServerTool) -> None:
    """Turning a tool on approves what it is now: the description and
    parameters the person was shown (docs/MCP_SERVERS_PLAN.md §7.3)."""
    await record_audit(db, user.id, "mcp_tool.approved", request=request,
                       details=f"server={server.id} tool={tool.name!r} was={tool.state} "
                               f"hash={tool.current_hash} flags={[f['code'] for f in tool.flags or []]}")
    await _note(db, server, user.id, "mcp.tool_approved",
                f"approved {tool.name} on {server.name}" + (" after it changed" if tool.state == "changed" else ""),
                tool=tool.name, **({"changed": True} if tool.state == "changed" else {}))
    mcp_trust.approve(tool)


@router.post("/{server_id}/oauth/start", summary="Start signing in to an MCP server with OAuth")
async def oauth_start(
    server_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The address to send the person to. An organization's server is
    signed in to by its owner or an admin, for all its agents (Q5)."""
    await check_rate_limit(f"rl:mcp_oauth:{current_user.id}", limit=10, window_seconds=60)
    server = await _managed_server(server_id, current_user, db)
    await _require_server_plan(db, server, current_user)
    try:
        url = await mcp_oauth.start(db, server, current_user.id)
    except mcp_oauth.OAuthError as exc:
        logger.info("mcp_oauth_start_failed server=%s code=%s", server.id, exc.code)
        raise _oauth_failed(exc) from exc
    return {"status": "success", "data": {"authorization_url": url}}


@router.delete("/{server_id}/oauth", summary="Sign out of an MCP server")
async def oauth_disconnect(
    server_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    server = await _managed_server(server_id, current_user, db)
    await record_audit(db, current_user.id, "mcp_server.signed_out", request=request, details=f"server={server.id}")
    await _note(db, server, current_user.id, "mcp.signed_out", f"signed out of MCP server {server.name}")
    await mcp_oauth.disconnect(db, server)
    await db.refresh(server)
    return {"status": "success", "data": _server_detail_out(server, await _counts(db, server.id))}


def _tool_out(tool: McpServerTool) -> dict:
    out = McpServerToolOut.model_validate(tool).model_dump()
    out["risk"] = mcp_trust.risk(tool.annotations)
    out["approved_definition"] = tool.approved_def if tool.state == "changed" else None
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
