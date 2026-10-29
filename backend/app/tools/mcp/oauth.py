"""Signing in to an MCP server with OAuth 2.1 (docs/MCP_SERVERS_PLAN.md §7.4).

The SDK's own flow waits, in one call, for the person to come back from the
sign-in page; a web app gets them back in another request. So the flow is
split here, built on the SDK's pieces (discovery, metadata checks,
registration, iss):

- ``start``: find how the server signs in (protected resource metadata →
  authorization server metadata, the issuer checked), get a client (a
  Client ID Metadata Document when the server takes one, else Dynamic Client
  Registration), and send the person to sign in — PKCE S256, the server as
  ``resource``, a single-use ``state`` bound to them (Redis, 10 minutes);
- ``finish``: back from signing in: the state, then ``iss`` (RFC 9207), then
  the code for tokens; the tokens are kept encrypted on the server, bound to
  the issuer;
- ``authorization``: the header for a call, refreshed before it expires —
  one refresh at a time per server (a row lock: refresh tokens rotate). A
  refused refresh means signing in again (``needs_sign_in``).

Every request — metadata, registration, tokens — goes through the pinned
transport (tools/mcp/transport.py): those addresses come from the server.
"""

from __future__ import annotations

import asyncio
import json
import logging
import secrets as pysecrets
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode, urlparse

import httpx2
from mcp.client.auth import PKCEParameters
from mcp.client.auth.utils import (
    build_oauth_authorization_server_metadata_discovery_urls,
    build_protected_resource_metadata_discovery_urls,
    create_client_registration_request,
    create_oauth_metadata_request,
    extract_resource_metadata_from_www_auth,
    extract_scope_from_www_auth,
    get_client_metadata_scopes,
    handle_auth_metadata_response,
    handle_protected_resource_response,
    handle_registration_response,
    issuers_match,
    validate_metadata_issuer,
)
from mcp.shared.auth import OAuthClientMetadata, OAuthMetadata, OAuthToken
from mcp.shared.auth_utils import check_resource_allowed, resource_url_from_server_url
from pydantic import AnyUrl, ValidationError

from app.config import get_settings
from app.tools.mcp.connection import McpConnectError, _redact
from app.tools.mcp.transport import http_client
from app.utils.crypto import decrypt_api_key, encrypt_api_key

logger = logging.getLogger(__name__)

REDIRECT_PATH = "/mcp-servers/oauth/callback"
CLIENT_DOCUMENT_PATH = "/api/v1/mcp-servers/oauth/client.json"
STATE_TTL = 600
# A token this close to expiring is refreshed before a call.
REFRESH_MARGIN = timedelta(minutes=2)
HTTP_TIMEOUT = 15.0
GRANTS = ["authorization_code", "refresh_token"]


class OAuthError(Exception):
    """A sign-in that can't go on; ``message`` is safe to show."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


@dataclass
class Plan:
    """How a server signs in, as discovered."""
    issuer: str
    authorization_endpoint: str
    token_endpoint: str
    registration_endpoint: str | None
    revocation_endpoint: str | None
    resource: str | None
    scope: str | None
    cimd: bool
    iss_supported: bool


def redirect_uri() -> str:
    return get_settings().FRONTEND_URL.rstrip("/") + REDIRECT_PATH


def client_document_url() -> str | None:
    """Heedpilot's Client ID Metadata Document — only where an authorization
    server can fetch it (an https address)."""
    base = (get_settings().PUBLIC_API_URL or "").rstrip("/")
    return base + CLIENT_DOCUMENT_PATH if base.startswith("https://") else None


def client_document() -> dict[str, Any]:
    url = client_document_url()
    return {
        "client_id": url, "client_name": "Heedpilot", "client_uri": get_settings().FRONTEND_URL,
        "redirect_uris": [redirect_uri()], "grant_types": GRANTS, "response_types": ["code"],
        "token_endpoint_auth_method": "none",
    }


def _web_url(url: str | None, what: str) -> str:
    """An endpoint from someone's metadata: http(s) only — https outside
    development (a person's browser is sent to one of them)."""
    parsed = urlparse(url or "")
    allowed = ("https", "http") if get_settings().DEBUG else ("https",)
    if parsed.scheme not in allowed or not parsed.netloc:
        raise OAuthError("bad_metadata", f"The server's sign-in {what} isn't a usable https address")
    return str(url)


def _origin(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}"


async def discover(server_url: str) -> Plan | None:
    """How *server_url* signs in with OAuth; None when it doesn't say it does."""
    async with http_client({}, read_timeout=HTTP_TIMEOUT) as hc:
        try:
            first = await hc.post(server_url, json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
                                  headers={"Accept": "application/json, text/event-stream"})
        except httpx2.HTTPError as exc:
            raise OAuthError("unreachable", "Couldn't reach the server") from exc
        challenged = first.status_code in (401, 403)
        www = extract_resource_metadata_from_www_auth(first) if challenged else None
        scope_hint = extract_scope_from_www_auth(first) if challenged else None

        prm = None
        for url in build_protected_resource_metadata_discovery_urls(www, server_url):
            try:
                prm = await handle_protected_resource_response(await hc.send(create_oauth_metadata_request(url)))
            except httpx2.HTTPError:
                prm = None
            if prm:
                if prm.resource and not check_resource_allowed(resource_url_from_server_url(server_url), str(prm.resource)):
                    raise OAuthError("bad_metadata", "The server's sign-in is for another address")
                break
        if prm is None and not challenged:
            return None

        auth_server = str(prm.authorization_servers[0]) if prm and prm.authorization_servers else None
        expected = auth_server or _origin(server_url)
        asm: OAuthMetadata | None = None
        for url in build_oauth_authorization_server_metadata_discovery_urls(auth_server, server_url):
            try:
                ok, found = await handle_auth_metadata_response(await hc.send(create_oauth_metadata_request(url)))
            except httpx2.HTTPError:
                break
            if not ok:
                break
            if found:
                if auth_server is None and issuers_match(str(found.issuer), expected):
                    expected = str(found.issuer)
                try:
                    validate_metadata_issuer(found, expected)
                except Exception as exc:
                    raise OAuthError("bad_metadata", "The sign-in server named another issuer than expected") from exc
                asm = found
                break
    if asm is None:
        if prm is None:
            return None  # a 401 without OAuth metadata: a token or key, not a sign-in
        raise OAuthError("bad_metadata", "The server names a sign-in server that doesn't describe itself")
    methods = asm.code_challenge_methods_supported
    if methods is not None and "S256" not in methods:
        raise OAuthError("bad_metadata", "The sign-in server doesn't support PKCE (S256)")
    resource = resource_url_from_server_url(server_url)
    if prm and prm.resource and check_resource_allowed(resource, str(prm.resource)):
        resource = str(prm.resource)
    return Plan(
        issuer=str(asm.issuer),
        authorization_endpoint=_web_url(str(asm.authorization_endpoint), "page"),
        token_endpoint=_web_url(str(asm.token_endpoint), "token address"),
        registration_endpoint=_web_url(str(asm.registration_endpoint), "registration") if asm.registration_endpoint else None,
        revocation_endpoint=str(asm.revocation_endpoint) if asm.revocation_endpoint else None,
        resource=resource if prm is not None else None,
        scope=get_client_metadata_scopes(scope_hint, prm, asm, GRANTS),
        cimd=bool(asm.client_id_metadata_document_supported),
        iss_supported=bool(asm.authorization_response_iss_parameter_supported),
    )


def _encrypt(data: dict[str, Any]) -> str:
    return encrypt_api_key(json.dumps(data))


def _decrypt(blob: str | None) -> dict[str, Any]:
    return json.loads(decrypt_api_key(blob)) if blob else {}


def preregistered_client(app_key: str | None) -> dict[str, Any] | None:
    """Heedpilot's own OAuth app for a directory app that takes only clients
    set up by hand (MCP_OAUTH_CLIENTS), or None."""
    raw = get_settings().MCP_OAUTH_CLIENTS
    if not app_key or not raw:
        return None
    try:
        found = json.loads(raw).get(app_key)
    except (ValueError, AttributeError):
        logger.warning("mcp_oauth_clients_unreadable")
        return None
    if not isinstance(found, dict) or not found.get("client_id"):
        return None
    secret = found.get("client_secret") or None
    method = found.get("auth_method") or ("client_secret_post" if secret else "none")
    if method not in ("none", "client_secret_post", "client_secret_basic"):
        return None
    return {"client_id": str(found["client_id"]), "client_secret": secret, "auth_method": method}


async def _client(plan: Plan, saved: dict[str, Any], app_key: str | None = None) -> dict[str, Any]:
    """The client to sign in as: Heedpilot's own for the app when it has
    one set up, else the one registered before with this issuer (and this
    redirect), else a new one."""
    own = preregistered_client(app_key)
    if own:
        return {**own, "kind": "preregistered", "issuer": plan.issuer, "redirect_uri": redirect_uri()}
    if saved.get("issuer") and issuers_match(saved["issuer"], plan.issuer) and saved.get("redirect_uri") == redirect_uri():
        return saved
    document = client_document_url()
    if document and plan.cimd:
        return {"client_id": document, "auth_method": "none", "kind": "cimd", "issuer": plan.issuer,
                "redirect_uri": redirect_uri()}
    if not plan.registration_endpoint:
        if app_key:
            raise OAuthError("not_set_up", "Heedpilot isn't set up to sign in to this app yet — an administrator "
                                           "adds its OAuth app first")
        raise OAuthError("no_registration", "This server's sign-in needs a client set up by hand, which isn't supported yet")
    metadata = OAuthClientMetadata(redirect_uris=[AnyUrl(redirect_uri())], client_name="Heedpilot", grant_types=GRANTS,
                                   response_types=["code"], token_endpoint_auth_method="none", scope=plan.scope)
    asm = OAuthMetadata.model_validate({"issuer": plan.issuer, "authorization_endpoint": plan.authorization_endpoint,
                                        "token_endpoint": plan.token_endpoint,
                                        "registration_endpoint": plan.registration_endpoint})
    async with http_client({}, read_timeout=HTTP_TIMEOUT) as hc:
        try:
            info = await handle_registration_response(
                await hc.send(create_client_registration_request(asm, metadata, _origin(plan.issuer))))
        except Exception as exc:
            logger.info("mcp_oauth_registration_failed issuer=%s", plan.issuer)
            raise OAuthError("registration", "The sign-in server refused to register Heedpilot") from exc
    method = info.token_endpoint_auth_method or "none"
    if method not in ("none", "client_secret_post", "client_secret_basic"):
        raise OAuthError("registration", "The sign-in server gave a client Heedpilot can't use")
    return {"client_id": info.client_id, "client_secret": info.client_secret, "auth_method": method, "kind": "dcr",
            "issuer": plan.issuer, "redirect_uri": redirect_uri()}


def _state_key(state: str) -> str:
    return f"mcp_oauth:{state}"


async def start(db: Any, server: Any, user_id: str) -> str:
    """The address to send the person to, to sign in to *server*. Commits."""
    from app.core.redis_client import get_redis
    plan = await discover(server.url)
    if plan is None:
        raise OAuthError("not_oauth", "This server doesn't sign in with OAuth — give it a token or key instead")
    saved = await asyncio.to_thread(_decrypt, server.oauth_client_encrypted) if server.oauth_client_encrypted else {}
    client = await _client(plan, saved, getattr(server, "app_key", None))
    pkce = PKCEParameters.generate()
    state = pysecrets.token_urlsafe(32)
    pending = {"server_id": server.id, "user_id": user_id, "verifier": pkce.code_verifier, "plan": asdict(plan)}
    await (await get_redis()).set(_state_key(state), await asyncio.to_thread(_encrypt, pending), ex=STATE_TTL)
    server.oauth_client_encrypted = await asyncio.to_thread(
        _encrypt, {**client, "token_endpoint": plan.token_endpoint, "resource": plan.resource,
                   "revocation_endpoint": plan.revocation_endpoint})
    server.oauth_issuer = plan.issuer[:500]
    await db.commit()
    params = {"response_type": "code", "client_id": client["client_id"], "redirect_uri": redirect_uri(), "state": state,
              "code_challenge": pkce.code_challenge, "code_challenge_method": "S256"}
    if plan.resource:
        params["resource"] = plan.resource
    if plan.scope:
        params["scope"] = plan.scope
        if "offline_access" in plan.scope.split():
            params["prompt"] = "consent"
    joiner = "&" if urlparse(plan.authorization_endpoint).query else "?"
    return f"{plan.authorization_endpoint}{joiner}{urlencode(params)}"


def _token_request(client: dict[str, Any], data: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
    """Client authentication for the token endpoint (RFC 6749 §2.3.1)."""
    import base64
    from urllib.parse import quote
    headers = {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}
    data = {**data, "client_id": client["client_id"]}
    secret = client.get("client_secret")
    if client.get("auth_method") == "client_secret_basic" and secret:
        raw = f"{quote(client['client_id'], safe='')}:{quote(secret, safe='')}".encode()
        headers["Authorization"] = f"Basic {base64.b64encode(raw).decode()}"
    elif client.get("auth_method") == "client_secret_post" and secret:
        data["client_secret"] = secret
    return data, headers


async def _post_token(client: dict[str, Any], token_endpoint: str, data: dict[str, str]) -> httpx2.Response:
    body, headers = _token_request(client, data)
    async with http_client({}, read_timeout=HTTP_TIMEOUT) as hc:
        return await hc.post(token_endpoint, data=body, headers=headers)


def _parse_token(response: httpx2.Response) -> OAuthToken:
    try:
        return OAuthToken.model_validate_json(response.content)
    except ValidationError as exc:
        raise OAuthError("token", "The sign-in server answered with something that isn't a token") from exc


async def _store(server: Any, token: OAuthToken, previous: dict[str, Any] | None = None) -> None:
    prior = previous or {}
    data = {"access_token": token.access_token,
            # A refresh may leave out the refresh token (not rotated) or the scope (unchanged).
            "refresh_token": token.refresh_token or prior.get("refresh_token"),
            "scope": token.scope or prior.get("scope")}
    server.oauth_token_encrypted = await asyncio.to_thread(_encrypt, data)
    server.oauth_expires_at = (datetime.now(timezone.utc) + timedelta(seconds=token.expires_in)
                               if token.expires_in else None)
    server.needs_sign_in = False


async def finish(db: Any, user_id: str, state: str, code: str, iss: str | None) -> Any:
    """Back from signing in: the server, signed in. Commits. Raises OAuthError."""
    from sqlalchemy import select

    from app.core import org_scope
    from app.core.redis_client import get_redis
    from app.models.mcp_server import McpServer
    blob = await (await get_redis()).getdel(_state_key(state))
    if not blob:
        raise OAuthError("expired", "This sign-in expired or was already used — start it again")
    pending = await asyncio.to_thread(_decrypt, blob if isinstance(blob, str) else blob.decode())
    if pending["user_id"] != user_id:
        raise OAuthError("not_yours", "This sign-in was started by someone else")
    plan = Plan(**pending["plan"])
    # RFC 9207: the response names the issuer it came from, when it says it does.
    if iss is not None and not issuers_match(iss, plan.issuer):
        raise OAuthError("issuer", "The sign-in came back from another server than it went to")
    if iss is None and plan.iss_supported:
        raise OAuthError("issuer", "The sign-in came back without saying which server it came from")
    server = (await db.execute(select(McpServer).where(McpServer.id == pending["server_id"], McpServer.is_active.is_(True))
                               .with_for_update())).scalar_one_or_none()
    if server is None or not await org_scope.can_manage(db, user_id, server):
        raise OAuthError("gone", "This server was deleted, or you can no longer change it")
    client = await asyncio.to_thread(_decrypt, server.oauth_client_encrypted)
    data = {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri(),
            "code_verifier": pending["verifier"]}
    if plan.resource:
        data["resource"] = plan.resource
    try:
        response = await _post_token(client, plan.token_endpoint, data)
    except httpx2.HTTPError as exc:
        raise OAuthError("unreachable", "Couldn't reach the sign-in server") from exc
    if response.status_code != 200:
        logger.info("mcp_oauth_token_refused server=%s status=%s", server.id, response.status_code)
        raise OAuthError("token", f"The sign-in server refused the sign-in ({response.status_code})")
    await _store(server, _parse_token(response))
    server.auth_type = "oauth"
    server.auth_config_encrypted = None
    server.oauth_signed_in_by, server.oauth_signed_in_at = user_id, datetime.now(timezone.utc)
    server.last_error = None
    await db.commit()
    return server


def _sign_in_again(server_name: str) -> McpConnectError:
    return McpConnectError("sign_in", f"Sign in to {server_name} again (MCP Servers → Connection)")


async def authorization(server: Any) -> str:
    """The Authorization header for a call to *server*, fresh. Raises McpConnectError."""
    if server.needs_sign_in or not server.oauth_token_encrypted:
        raise _sign_in_again(server.name)
    expires = server.oauth_expires_at
    if expires is not None and expires - datetime.now(timezone.utc) < REFRESH_MARGIN:
        return await refresh(server.id)
    token = await asyncio.to_thread(_decrypt, server.oauth_token_encrypted)
    return f"Bearer {token['access_token']}"


async def refresh(server_id: str, *, force: bool = False) -> str:
    """Refresh *server_id*'s token — one refresh at a time (a row lock):
    whoever waited finds it fresh. A refusal means signing in again."""
    from sqlalchemy import select

    from app.core.database import AsyncSessionFactory
    from app.models.mcp_server import McpServer
    from app.tools.mcp import health
    async with AsyncSessionFactory() as db:
        server = (await db.execute(select(McpServer).where(McpServer.id == server_id).with_for_update())).scalar_one()
        if server.needs_sign_in or not server.oauth_token_encrypted:
            raise _sign_in_again(server.name)
        tokens = await asyncio.to_thread(_decrypt, server.oauth_token_encrypted)
        expires = server.oauth_expires_at
        if not force and (expires is None or expires - datetime.now(timezone.utc) >= REFRESH_MARGIN):
            return f"Bearer {tokens['access_token']}"  # someone refreshed it meanwhile
        client = await asyncio.to_thread(_decrypt, server.oauth_client_encrypted)
        if not tokens.get("refresh_token") or not client.get("token_endpoint"):
            await health.needs_sign_in(db, server, "The sign-in expired")
            await db.commit()
            raise _sign_in_again(server.name)
        data = {"grant_type": "refresh_token", "refresh_token": tokens["refresh_token"]}
        if client.get("resource"):
            data["resource"] = client["resource"]
        try:
            response = await _post_token(client, client["token_endpoint"], data)
        except httpx2.HTTPError as exc:
            raise McpConnectError("unreachable", "Couldn't reach the sign-in server to refresh the sign-in") from exc
        if response.status_code in (400, 401):
            # invalid_grant and the like: revoked, expired, or used — only signing in again helps.
            logger.info("mcp_oauth_refresh_refused server=%s status=%s", server.id, response.status_code)
            await health.needs_sign_in(db, server, "The sign-in was refused when refreshed")
            await db.commit()
            raise _sign_in_again(server.name)
        if response.status_code != 200:
            raise McpConnectError("unreachable", _redact(f"The sign-in server answered {response.status_code}"))
        try:
            token = _parse_token(response)
        except OAuthError as exc:
            raise McpConnectError("protocol", exc.message) from exc
        await _store(server, token, tokens)
        await db.commit()
        return f"Bearer {token.access_token}"


async def disconnect(db: Any, server: Any) -> None:
    """Forget the sign-in (and tell the sign-in server, if it listens). Commits."""
    client = await asyncio.to_thread(_decrypt, server.oauth_client_encrypted) if server.oauth_client_encrypted else {}
    tokens = await asyncio.to_thread(_decrypt, server.oauth_token_encrypted) if server.oauth_token_encrypted else {}
    endpoint = client.get("revocation_endpoint")
    if endpoint and tokens.get("refresh_token"):
        try:
            body, headers = _token_request(client, {"token": tokens["refresh_token"], "token_type_hint": "refresh_token"})
            async with http_client({}, read_timeout=HTTP_TIMEOUT) as hc:
                await hc.post(_web_url(endpoint, "revocation address"), data=body, headers=headers)
        except Exception:
            logger.info("mcp_oauth_revoke_failed server=%s", server.id)
    server.oauth_token_encrypted = None
    server.oauth_expires_at = None
    server.oauth_signed_in_by = server.oauth_signed_in_at = None
    server.needs_sign_in = True
    await db.commit()
