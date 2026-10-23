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
