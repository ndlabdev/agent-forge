"""MCP MC3 — signing in to a server with OAuth 2.1 (docs/MCP_SERVERS_PLAN.md
§7.4), against the SDK's own authorization server, on real Postgres: a
probe says a server wants a sign-in; start sends the person there (PKCE S256,
the server as resource, a registered client); finish takes the state once,
from the person who started, from the issuer it went to; tokens are kept
encrypted, refreshed before they expire — one refresh at a time — and a
refused refresh means signing in again (its managers hear, once). Skipped
unless TEST_PG_URL."""

from __future__ import annotations

import asyncio
import time
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from sqlalchemy import select, update

from tests.mcp_servers import AuthServer, oauth_server, serve, serve_at
from tests.test_mcp_servers_pg import _add, setup  # noqa: F401 — fixtures
from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


class Redis:
    """Enough of Redis for the sign-in state: set with expiry, getdel."""

    def __init__(self) -> None:
        self.kv: dict[str, tuple[str, float]] = {}

    async def set(self, k: str, v: str, ex: int | None = None, **_: Any) -> bool:
        self.kv[k] = (v, time.time() + (ex or 10**9))
        return True

    async def getdel(self, k: str) -> str | None:
        v = self.kv.pop(k, None)
        return v[0] if v and v[1] > time.time() else None

    async def delete(self, *ks: str) -> int:
        return sum(self.kv.pop(k, None) is not None for k in ks)


@pytest.fixture()
def redis(monkeypatch):
    from app.core import redis_client
    fake = Redis()

    async def get() -> Redis:
        return fake
    monkeypatch.setattr(redis_client, "get_redis", get)
    return fake


@pytest.fixture()
def secure():
    holder: dict[str, AuthServer] = {}

    def make(base: str):
        holder["auth"] = AuthServer(base)
        return oauth_server(base, holder["auth"])
    with serve_at(make) as base:
        yield {"url": f"{base}/mcp", "base": base, "auth": holder["auth"]}


async def _server(w: World, secure: dict, who: int = 0, **body: Any) -> dict:
    r = await _add(w, who, "Secure", secure["url"], auth_type="oauth", **body)
    assert r.status_code == 201, r.text
    return r.json()["data"]


async def _authorize(url: str) -> dict[str, str | None]:
    """The person on the sign-in page: signed in at once, sent back."""
    async with httpx.AsyncClient() as c:
        r = await c.get(url, follow_redirects=False)
    assert r.status_code in (302, 303, 307), r.text
    q = parse_qs(urlparse(r.headers["location"]).query)
    return {k: q[k][0] if k in q else None for k in ("code", "state", "iss")}


async def _sign_in(w: World, sid: str, who: int = 0) -> tuple[dict, dict]:
    w.as_user(who)
    r = await w.client.post(f"/api/v1/mcp-servers/{sid}/oauth/start")
    assert r.status_code == 200, r.text
    back = await _authorize(r.json()["data"]["authorization_url"])
    f = await w.client.post("/api/v1/mcp-servers/oauth/finish", json=back)
    return back, f


async def _row(w: World, sid: str):
    from app.models.mcp_server import McpServer
    async with w.factory() as db:
        return await db.get(McpServer, sid)


async def _turn_on_all(w: World, sid: str) -> list[str]:
    tools = (await w.client.get(f"/api/v1/mcp-servers/{sid}")).json()["data"]["tools"]
    for t in tools:
        await w.client.patch(f"/api/v1/mcp-servers/{sid}/tools/{t['id']}", json={"is_enabled": True})
    return [t["call_name"] for t in tools]


async def _call(w: World, names: list[str], who: int = 0) -> str:
    from app.core.org_scope import Scope
    from app.tools.registry import get_tools_async
    loaded = await get_tools_async(names, Scope(w.users[who].id, None))
    assert loaded, "no tool loaded"
    return await loaded[0]._run()


async def test_a_probe_says_how_a_server_wants_to_be_signed_in_to(w, secure):
    from starlette.applications import Starlette
    from starlette.responses import Response
    from starlette.routing import Route
    r = (await w.client.post("/api/v1/mcp-servers/probe", json={"url": secure["url"]})).json()["data"]
    assert (r["connected"], r["reason"], r["sign_in"]) == (False, "auth", "oauth")

    async def refuse(request):
        return Response("no", status_code=401)
    with serve(Starlette(routes=[Route("/mcp", refuse, methods=["GET", "POST"]),
                                 Route("/.well-known/{rest:path}", lambda r: Response(status_code=404))])) as base:
        r = (await w.client.post("/api/v1/mcp-servers/probe", json={"url": f"{base}/mcp"})).json()["data"]
    assert (r["reason"], r["sign_in"]) == ("auth", "token")


async def test_signing_in_end_to_end(w, secure, redis):
    from app.models.audit_log import AuditLog
    s = await _server(w, secure)
    assert s["status"] == "needs_sign_in"
    w.as_user(0)
    url = (await w.client.post(f"/api/v1/mcp-servers/{s['id']}/oauth/start")).json()["data"]["authorization_url"]
    q = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
    assert url.startswith(f"{secure['base']}/authorize?")
    assert (q["code_challenge_method"], q["resource"], q["response_type"]) == ("S256", secure["url"], "code")
    assert q["redirect_uri"].endswith("/mcp-servers/oauth/callback") and len(q["state"]) >= 40
    assert q["client_id"] in secure["auth"].clients  # registered (DCR)
    back = await _authorize(url)
    r = await w.client.post("/api/v1/mcp-servers/oauth/finish", json=back)
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert (d["status"], d["needs_sign_in"], d["auth_type"], d["oauth_signed_in_by_name"]) == (
        "connected", False, "oauth", w.users[0].name)
    assert d["discover"]["tools_found"] == 1 and "oauth_token_encrypted" not in r.text
    row = await _row(w, s["id"])
    issued = next(iter(secure["auth"].access))
    assert issued not in (row.oauth_token_encrypted or "") and row.oauth_expires_at is not None
    names = await _turn_on_all(w, s["id"])
    assert (await _call(w, names)).startswith("signed in")
    async with w.factory() as db:
        assert (await db.execute(select(AuditLog.action).where(AuditLog.action == "mcp_server.signed_in"))).scalars().all()


async def test_the_state_is_single_use_and_the_starters_only(w, secure, redis):
    s = await _server(w, secure)
    w.as_user(0)
    url = (await w.client.post(f"/api/v1/mcp-servers/{s['id']}/oauth/start")).json()["data"]["authorization_url"]
    back = await _authorize(url)
    w.as_user(1)
    other = await w.client.post("/api/v1/mcp-servers/oauth/finish", json=back)
    assert other.status_code == 400 and other.json()["detail"]["code"] == "OAUTH_NOT_YOURS"
    w.as_user(0)  # the attempt used it up: start again
    again = await w.client.post("/api/v1/mcp-servers/oauth/finish", json=back)
    assert again.json()["detail"]["code"] == "OAUTH_EXPIRED"
    made_up = await w.client.post("/api/v1/mcp-servers/oauth/finish", json={**back, "state": "x" * 43})
    assert made_up.json()["detail"]["code"] == "OAUTH_EXPIRED"
    # an expired one
    url = (await w.client.post(f"/api/v1/mcp-servers/{s['id']}/oauth/start")).json()["data"]["authorization_url"]
    back = await _authorize(url)
    for k, (v, _) in list(redis.kv.items()):
        redis.kv[k] = (v, time.time() - 1)
    assert (await w.client.post("/api/v1/mcp-servers/oauth/finish", json=back)).json()["detail"]["code"] == "OAUTH_EXPIRED"
    assert (await _row(w, s["id"])).needs_sign_in is True


async def test_a_sign_in_back_from_another_issuer_is_refused(w, secure, redis):
    s = await _server(w, secure)
    w.as_user(0)
    url = (await w.client.post(f"/api/v1/mcp-servers/{s['id']}/oauth/start")).json()["data"]["authorization_url"]
    back = await _authorize(url)
    r = await w.client.post("/api/v1/mcp-servers/oauth/finish", json={**back, "iss": "https://evil.example"})
    assert r.json()["detail"]["code"] == "OAUTH_ISSUER"
    assert (await _row(w, s["id"])).oauth_token_encrypted is None
    # a server that says it always names itself, and didn't
    from app.tools.mcp import oauth
    with pytest.raises(oauth.OAuthError) as e:
        url = (await w.client.post(f"/api/v1/mcp-servers/{s['id']}/oauth/start")).json()["data"]["authorization_url"]
        back = await _authorize(url)
        key = next(iter(redis.kv))
        import asyncio as _a
        pending = await _a.to_thread(oauth._decrypt, redis.kv[key][0])
        pending["plan"]["iss_supported"] = True
        redis.kv[key] = (await _a.to_thread(oauth._encrypt, pending), time.time() + 60)
        async with w.factory() as db:
            await oauth.finish(db, w.users[0].id, back["state"], back["code"], None)
    assert e.value.code == "issuer"


async def test_a_token_is_refreshed_before_it_expires_once_at_a_time(w, secure, redis):
    s = await _server(w, secure)
    secure["auth"].access_ttl = 30  # the first token: inside the refresh margin
    _, f = await _sign_in(w, s["id"])
    assert f.status_code == 200, f.text
    secure["auth"].access_ttl = 3600
    names = await _turn_on_all(w, s["id"])
    before = secure["auth"].refreshed
    from app.tools.mcp import oauth
    row = await _row(w, s["id"])
    got = await asyncio.gather(*(oauth.authorization(row) for _ in range(4)))
    assert secure["auth"].refreshed == before + 1  # one refresh; the others found it fresh
    assert len(set(got)) == 1
    assert (await _call(w, names)).startswith("signed in")


async def test_a_refused_refresh_means_signing_in_again_and_its_managers_hear_once(w, secure, redis):
    from app.models.notification import Notification
    s = await _server(w, secure)
    await _sign_in(w, s["id"])
    names = await _turn_on_all(w, s["id"])
    secure["auth"].refuse_refresh = True
    async with w.factory() as db:
        from app.models.mcp_server import McpServer
        await db.execute(update(McpServer).where(McpServer.id == s["id"]).values(oauth_expires_at=None))
        await db.commit()
    secure["auth"].revoke_all()  # the token no longer works, and the refresh is refused
    out = await _call(w, names)
    assert out.startswith("MCP tool error: Sign in to Secure again")
    row = await _row(w, s["id"])
    assert row.needs_sign_in is True and row.last_error
    card = (await w.client.get(f"/api/v1/mcp-servers/{s['id']}")).json()["data"]
    assert card["status"] == "needs_sign_in"
    assert (await _call(w, names)).startswith("MCP tool error: Sign in to Secure again")  # no second try
    await w.client.post(f"/api/v1/mcp-servers/{s['id']}/discover")
    async with w.factory() as db:
        notes = (await db.execute(select(Notification.title).where(
            Notification.user_id == w.users[0].id, Notification.event == "mcp_server_needs_sign_in"))).scalars().all()
    assert notes == ["Sign in to Secure again"]
    # signing in again makes it work
    secure["auth"].refuse_refresh = False
    _, f = await _sign_in(w, s["id"])
    assert f.json()["data"]["status"] == "connected"
    assert (await _call(w, names)).startswith("signed in")


async def test_a_revoked_token_gets_one_refresh(w, secure, redis):
    s = await _server(w, secure)
    await _sign_in(w, s["id"])
    names = await _turn_on_all(w, s["id"])
    secure["auth"].access.clear()  # revoked before it expired; the refresh token still good
    assert (await _call(w, names)).startswith("signed in")
    assert (await _row(w, s["id"])).needs_sign_in is False


async def test_signing_out_and_moving_the_server_forget_the_sign_in(w, secure, redis):
    s = await _server(w, secure)
    await _sign_in(w, s["id"])
    r = await w.client.delete(f"/api/v1/mcp-servers/{s['id']}/oauth")
    assert r.status_code == 200 and r.json()["data"]["status"] == "needs_sign_in"
    row = await _row(w, s["id"])
    assert (row.oauth_token_encrypted, row.oauth_signed_in_by) == (None, None)
    await _sign_in(w, s["id"])
    await w.client.patch(f"/api/v1/mcp-servers/{s['id']}", json={"url": secure["url"] + "?v=2"})
    row = await _row(w, s["id"])
    assert (row.needs_sign_in, row.oauth_token_encrypted) == (True, None)
    await _sign_in(w, s["id"])
    await w.client.patch(f"/api/v1/mcp-servers/{s['id']}", json={"auth_type": "bearer", "auth_config": {"token": "t"}})
    row = await _row(w, s["id"])
    assert (row.needs_sign_in, row.oauth_token_encrypted, row.auth_type) == (False, None, "bearer")


async def test_only_an_organizations_managers_sign_its_server_in(w, secure, redis):
    org = await w.org(0, [1])
    s = await _server(w, secure, 0, org_server=True)
    w.as_user(1)
    r = await w.client.post(f"/api/v1/mcp-servers/{s['id']}/oauth/start")
    assert r.status_code == 403
    # a member who got hold of the owner's sign-in state can't finish it
    w.as_user(0)
    url = (await w.client.post(f"/api/v1/mcp-servers/{s['id']}/oauth/start")).json()["data"]["authorization_url"]
    back = await _authorize(url)
    w.as_user(1)
    assert (await w.client.post("/api/v1/mcp-servers/oauth/finish", json=back)).json()["detail"]["code"] == "OAUTH_NOT_YOURS"
    assert org


async def test_metadata_that_points_elsewhere_is_refused(w, redis):
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse, Response
    from starlette.routing import Route

    def make(base: str):
        async def refuse(request):
            return Response("no", status_code=401, headers={
                "WWW-Authenticate": f'Bearer resource_metadata="{base}/.well-known/oauth-protected-resource/mcp"'})

        async def prm(request):
            return JSONResponse({"resource": "https://other.example/mcp", "authorization_servers": [base]})

        async def asm(request):  # a sign-in server that is fine: only the resource is wrong
            return JSONResponse({"issuer": base, "authorization_endpoint": f"{base}/authorize",
                                 "token_endpoint": f"{base}/token", "registration_endpoint": f"{base}/register",
                                 "response_types_supported": ["code"], "code_challenge_methods_supported": ["S256"]})
        return Starlette(routes=[Route("/mcp", refuse, methods=["GET", "POST"]),
                                 Route("/.well-known/oauth-protected-resource/mcp", prm),
                                 Route("/.well-known/oauth-authorization-server", asm)])
    with serve_at(make) as base:
        s = (await _add(w, 0, "Odd", f"{base}/mcp", auth_type="oauth")).json()["data"]
        r = await w.client.post(f"/api/v1/mcp-servers/{s['id']}/oauth/start")
    assert r.status_code == 400 and r.json()["detail"] == {
        "code": "OAUTH_BAD_METADATA", "message": "The server's sign-in is for another address"}


def test_endpoints_from_metadata_must_be_web_addresses(monkeypatch):
    from app.config import get_settings
    from app.tools.mcp import oauth
    monkeypatch.setattr(get_settings(), "DEBUG", False)
    for bad in ("javascript:alert(1)", "http://auth.example/authorize", "file:///etc/passwd", "", None):
        with pytest.raises(oauth.OAuthError):
            oauth._web_url(bad, "page")
    assert oauth._web_url("https://auth.example/authorize", "page") == "https://auth.example/authorize"


async def test_the_client_document_is_served_only_where_it_can_be_fetched(w, monkeypatch):
    from app.config import get_settings
    from app.tools.mcp import oauth
    monkeypatch.setattr(get_settings(), "PUBLIC_API_URL", "http://localhost:8000")
    assert (await w.client.get("/api/v1/mcp-servers/oauth/client.json")).status_code == 404
    monkeypatch.setattr(get_settings(), "PUBLIC_API_URL", "https://api.heedpilot.example")
    doc = (await w.client.get("/api/v1/mcp-servers/oauth/client.json")).json()
    assert doc["client_id"] == "https://api.heedpilot.example/api/v1/mcp-servers/oauth/client.json"
    assert doc["token_endpoint_auth_method"] == "none" and doc["redirect_uris"] == [oauth.redirect_uri()]
    # an authorization server that takes such documents gets it as the client — no registration
    plan = oauth.Plan(issuer="https://as.example", authorization_endpoint="https://as.example/a",
                      token_endpoint="https://as.example/t", registration_endpoint=None, revocation_endpoint=None,
                      resource=None, scope=None, cimd=True, iss_supported=False)
    client = await oauth._client(plan, {})
    assert (client["client_id"], client["kind"]) == (doc["client_id"], "cimd")


def test_client_authentication_at_the_token_endpoint():
    from app.tools.mcp import oauth
    data, headers = oauth._token_request({"client_id": "c", "auth_method": "none"}, {"token": "t"})
    assert data == {"token": "t", "client_id": "c"} and "Authorization" not in headers
    data, _ = oauth._token_request({"client_id": "c", "client_secret": "s", "auth_method": "client_secret_post"}, {})
    assert data == {"client_id": "c", "client_secret": "s"}
    data, headers = oauth._token_request({"client_id": "c:1", "client_secret": "s/2", "auth_method": "client_secret_basic"}, {})
    import base64
    assert "client_secret" not in data
    assert base64.b64decode(headers["Authorization"].split()[1]).decode() == "c%3A1:s%2F2"


def test_a_refusal_the_sdk_hides_is_still_a_refusal():
    from mcp.shared.exceptions import MCPError
    from mcp.types import ErrorData

    from app.tools.mcp.connection import classify
    from app.tools.mcp.transport import refusals
    hidden = MCPError.from_error_data(ErrorData(code=-32603, message="Server returned an error response"))
    refusals.set([])
    assert classify(hidden).reason == "protocol"
    refusals.set([401])
    err = classify(hidden)
    assert (err.reason, err.status) == ("auth", 401)
    refusals.set(None)
