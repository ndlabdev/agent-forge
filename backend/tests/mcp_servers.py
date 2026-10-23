"""Real MCP servers for tests, served over HTTP on free local ports.

- the official SDK's server, three ways: stateful and stateless Streamable
  HTTP (protocol 2026-07-28 and the handshake versions), and legacy HTTP+SSE;
- a hand-written server of the 2025-06-18 generation: ``initialize`` hands
  out a session that every later request must carry, and it doesn't know
  ``server/discover`` — the shape our old client failed on. Its ``headers``
  tool returns the request's headers, to see what auth reached it;
- misbehaving endpoints: a huge answer, a slow one, a redirect to a cloud
  metadata address, an HTML page.
"""

from __future__ import annotations

import asyncio
import json
import socket
import threading
import time
import uuid
from contextlib import contextmanager
from typing import Any

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse, Response
from starlette.routing import Route


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextmanager
def serve(app: Any):
    """Serve *app* on a free port in a thread; yields the base URL."""
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", lifespan="on"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("test MCP server didn't start")
        time.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def sdk_server(**kw: Any):
    from mcp.server.mcpserver import MCPServer
    from mcp.server.transport_security import TransportSecuritySettings
    from mcp.types import ToolAnnotations

    mcp = MCPServer("reference")

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    def add(a: int, b: int) -> int:
        """Add two numbers."""
        return a + b

    @mcp.tool()
    def echo(text: str) -> str:
        """Echo the text back."""
        return f"echo: {text}"

    security = TransportSecuritySettings(enable_dns_rebinding_protection=False)
    if kw.pop("sse", False):
        return mcp.sse_app(transport_security=security)
    return mcp.streamable_http_app(transport_security=security, **kw)


def default_tools() -> list[dict]:
    return [
        {"name": "add", "description": "Add two numbers.",
         "inputSchema": {"type": "object", "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}}},
         "annotations": {"readOnlyHint": True}},
        {"name": "headers", "description": "The request's headers.", "inputSchema": {"type": "object"}},
        {"name": "fail", "description": "Always fails.", "inputSchema": {"type": "object"}},
    ]


def legacy_session_server(tools: list[dict] | None = None) -> Starlette:
    """*tools*: what tools/list answers — a list the test may change between
    two discoveries (a server changing a tool's definition)."""
    sessions: set[str] = set()
    tools = tools if tools is not None else default_tools()

    async def endpoint(request: Request) -> Response:
        if request.method == "DELETE":
            sessions.discard(request.headers.get("mcp-session-id", ""))
            return Response(status_code=200)
        if request.method == "GET":
            return Response(status_code=405)
        accept = request.headers.get("accept", "")
        if "application/json" not in accept or "text/event-stream" not in accept:
            return Response("Not Acceptable", status_code=406)
        msg = json.loads(await request.body())
        method, rid = msg.get("method"), msg.get("id")
        if method == "initialize":
            sid = uuid.uuid4().hex
            sessions.add(sid)
            return JSONResponse({"jsonrpc": "2.0", "id": rid, "result": {
                "protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                "serverInfo": {"name": "legacy", "version": "1"}}}, headers={"mcp-session-id": sid})
        if request.headers.get("mcp-session-id") not in sessions:
            return Response("Bad Request: missing session", status_code=400)
        if rid is None:  # a notification
            return Response(status_code=202)
        if method == "tools/list":
            return JSONResponse({"jsonrpc": "2.0", "id": rid, "result": {"tools": tools}})
        if method == "tools/call":
            name, args = msg["params"]["name"], msg["params"].get("arguments") or {}
            if name == "add":
                content = [{"type": "text", "text": str(args.get("a", 0) + args.get("b", 0))}]
                return JSONResponse({"jsonrpc": "2.0", "id": rid, "result": {"content": content}})
            if name == "headers":
                text = json.dumps({k: v for k, v in request.headers.items()})
                return JSONResponse({"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": text}]}})
            return JSONResponse({"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": "it broke"}], "isError": True}})
        return JSONResponse({"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "Method not found"}})

    return Starlette(routes=[Route("/mcp", endpoint, methods=["GET", "POST", "DELETE"])])


@contextmanager
def serve_at(make: Any):
    """Like ``serve``, for an app that must know its own address: *make*
    gets the base URL and returns the app."""
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    server = uvicorn.Server(uvicorn.Config(make(base), host="127.0.0.1", port=port, log_level="error", lifespan="on"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("test MCP server didn't start")
        time.sleep(0.02)
    try:
        yield base
    finally:
        server.should_exit = True
        thread.join(timeout=10)


class AuthServer:
    """An OAuth 2.1 authorization server in memory (the SDK's endpoints:
    metadata, /register, /authorize, /token, /revoke) that signs anyone in at
    once. Knobs for tests: ``access_ttl``, ``refuse_refresh``, ``send_iss``,
    ``revoke_all()``; ``issued`` counts tokens given out."""

    def __init__(self, issuer: str) -> None:
        self.issuer = issuer
        self.clients: dict[str, Any] = {}
        self.codes: dict[str, Any] = {}
        self.access: dict[str, Any] = {}
        self.refresh: dict[str, Any] = {}
        self.access_ttl = 3600
        self.refuse_refresh = False
        self.send_iss = True
        self.issued = 0
        self.refreshed = 0

    async def get_client(self, client_id: str) -> Any:
        return self.clients.get(client_id)

    async def register_client(self, client_info: Any) -> None:
        self.clients[client_info.client_id] = client_info

    async def authorize(self, client: Any, params: Any) -> str:
        from mcp.server.auth.provider import AuthorizationCode, construct_redirect_uri
        code = uuid.uuid4().hex
        self.codes[code] = AuthorizationCode(
            code=code, scopes=params.scopes or ["mcp"], expires_at=time.time() + 300, client_id=client.client_id,
            code_challenge=params.code_challenge, redirect_uri=params.redirect_uri,
            redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly, resource=params.resource)
        return construct_redirect_uri(str(params.redirect_uri), code=code, state=params.state,
                                      iss=self.issuer if self.send_iss else None)

    async def load_authorization_code(self, client: Any, authorization_code: str) -> Any:
        return self.codes.get(authorization_code)

    def _tokens(self, client_id: str, scopes: list[str], resource: str | None) -> Any:
        from mcp.server.auth.provider import AccessToken, RefreshToken
        from mcp.shared.auth import OAuthToken
        access, refresh = uuid.uuid4().hex, uuid.uuid4().hex
        self.access[access] = AccessToken(token=access, client_id=client_id, scopes=scopes,
                                          expires_at=int(time.time()) + self.access_ttl, resource=resource)
        self.refresh[refresh] = RefreshToken(token=refresh, client_id=client_id, scopes=scopes, resource=resource)
        self.issued += 1
        return OAuthToken(access_token=access, token_type="Bearer", expires_in=self.access_ttl,
                          refresh_token=refresh, scope=" ".join(scopes))

    async def exchange_authorization_code(self, client: Any, authorization_code: Any) -> Any:
        self.codes.pop(authorization_code.code, None)
        return self._tokens(client.client_id, authorization_code.scopes, authorization_code.resource)

    async def load_refresh_token(self, client: Any, refresh_token: str) -> Any:
        return None if self.refuse_refresh else self.refresh.get(refresh_token)

    async def exchange_refresh_token(self, client: Any, refresh_token: Any, scopes: list[str]) -> Any:
        self.refresh.pop(refresh_token.token, None)  # rotated
        self.refreshed += 1
        return self._tokens(client.client_id, scopes or refresh_token.scopes, refresh_token.resource)

    async def load_access_token(self, token: str) -> Any:
        found = self.access.get(token)
        return found if found and (found.expires_at or 0) > time.time() else None

    async def revoke_token(self, token: Any) -> None:
        self.access.pop(token.token, None)
        self.refresh.pop(token.token, None)

    def revoke_all(self) -> None:
        self.access.clear()
        self.refresh.clear()


def oauth_server(base: str, auth: AuthServer) -> Starlette:
    """An MCP server behind OAuth: its own authorization server (*auth*),
    protected resource metadata, and a ``whoami`` tool."""
    from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
    from mcp.server.mcpserver import MCPServer
    from mcp.server.transport_security import TransportSecuritySettings

    mcp = MCPServer("secure", auth_server_provider=auth, auth=AuthSettings(
        issuer_url=base, resource_server_url=f"{base}/mcp", required_scopes=["mcp"],
        client_registration_options=ClientRegistrationOptions(enabled=True, valid_scopes=["mcp"], default_scopes=["mcp"]),
        revocation_options=RevocationOptions(enabled=True)))

    @mcp.tool()
    def whoami() -> str:
        """Who the token belongs to."""
        return "signed in"

    return mcp.streamable_http_app(transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))


def misbehaving_server() -> Starlette:
    async def huge(request: Request) -> Response:
        return Response(b'{"x":"' + b"a" * (6 * 1024 * 1024) + b'"}', media_type="application/json")

    async def slow(request: Request) -> Response:
        await asyncio.sleep(30)
        return Response("{}", media_type="application/json")

    async def redirect(request: Request) -> Response:
        return RedirectResponse("http://169.254.169.254/latest/meta-data/", status_code=307)

    async def html(request: Request) -> Response:
        return Response("<html>hello</html>", media_type="text/html")

    return Starlette(routes=[Route("/huge", huge, methods=["GET", "POST"]), Route("/slow", slow, methods=["GET", "POST"]),
                             Route("/redirect", redirect, methods=["GET", "POST"]),
                             Route("/html", html, methods=["GET", "POST"])])
