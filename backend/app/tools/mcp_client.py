"""Lightweight MCP (Model Context Protocol) client using httpx.

Supports SSE and Streamable HTTP transports without requiring the
heavy `mcp` SDK. Implements just the subset needed for tool discovery
and execution: initialize, tools/list, tools/call.
"""

from __future__ import annotations

import json
import logging
import uuid
from typing import Any
from urllib.parse import urljoin

import httpx

from app.tools._ssrf import resolve_pinned

logger = logging.getLogger(__name__)

_MAX_RESPONSE_BYTES = 5 * 1024 * 1024  # 5 MB
_CONNECT_TIMEOUT = 15
_READ_TIMEOUT = 30


def _jsonrpc_request(method: str, params: dict | None = None) -> dict:
    """Build a JSON-RPC 2.0 request."""
    req: dict[str, Any] = {
        "jsonrpc": "2.0",
        "id": str(uuid.uuid4()),
        "method": method,
    }
    if params:
        req["params"] = params
    return req


def _parse_sse_data(line: str) -> str | None:
    """Extract data from an SSE line."""
    if line.startswith("data: "):
        return line[6:]
    if line.startswith("data:"):
        return line[5:]
    return None


class McpClient:
    """MCP client that communicates over HTTP/SSE with an MCP server.

    Use as an async context manager to share an httpx client across calls::

        async with McpClient(url=...) as client:
            await client.initialize()
            tools = await client.list_tools()
            result = await client.call_tool("my_tool", {"arg": "val"})
    """

    def __init__(
        self,
        url: str,
        transport: str = "sse",
        auth_headers: dict[str, str] | None = None,
    ) -> None:
        self._url = url
        self._transport = transport
        self._auth_headers = auth_headers or {}
        self._session_url: str | None = None
        self._initialized = False
        self._http: httpx.AsyncClient | None = None
        self._owns_http = False

    async def __aenter__(self) -> McpClient:
        timeout = httpx.Timeout(connect=_CONNECT_TIMEOUT, read=_READ_TIMEOUT, write=10, pool=10)
        self._http = httpx.AsyncClient(timeout=timeout)
        self._owns_http = True
        return self

    async def __aexit__(self, *exc: object) -> None:
        if self._owns_http and self._http:
            await self._http.aclose()
            self._http = None

    def _get_http(self) -> httpx.AsyncClient:
        """Return the shared httpx client, creating an unmanaged one if needed."""
        if self._http is None:
            timeout = httpx.Timeout(connect=_CONNECT_TIMEOUT, read=_READ_TIMEOUT, write=10, pool=10)
            self._http = httpx.AsyncClient(timeout=timeout, follow_redirects=False)
            self._owns_http = True
        return self._http

    async def close(self) -> None:
        """Explicitly close the underlying httpx client."""
        if self._owns_http and self._http:
            await self._http.aclose()
            self._http = None

    async def _post(self, client: httpx.AsyncClient, url: str, payload: dict) -> httpx.Response:
        """POST JSON-RPC to *url*, pinning the socket to the validated IP so a
        DNS-rebinding (TOCTOU) attacker can't redirect us to an internal address
        between validation and connect. SNI/Host/cert-verify stay on the
        hostname so TLS still works. Re-validates on every call."""
        pinned, host, ext = await resolve_pinned(url)
        return await client.post(
            pinned, json=payload,
            headers={**self._auth_headers, "Content-Type": "application/json", "Host": host},
            extensions=ext,
        )

    async def initialize(self) -> dict:
        """Send initialize request and return server capabilities."""
        if self._transport == "sse":
            return await self._initialize_sse()
        return await self._initialize_streamable()

    async def _initialize_sse(self) -> dict:
        """SSE transport: open SSE stream to get session endpoint, then POST initialize."""
        client = self._get_http()
        # Open SSE connection (pinned to the validated IP) to discover the endpoint
        sse_pinned, sse_host, sse_ext = await resolve_pinned(self._url)
        async with client.stream("GET", sse_pinned, headers={
            **self._auth_headers,
            "Accept": "text/event-stream",
            "Host": sse_host,
        }, extensions=sse_ext) as sse_resp:
            sse_resp.raise_for_status()
            async for line in sse_resp.aiter_lines():
                line = line.strip()
                if not line:
                    continue
                if line.startswith("event: endpoint"):
                    continue
                data = _parse_sse_data(line)
                if data:
                    # The endpoint URL may be relative to the SSE URL
                    self._session_url = self._resolve_url(data.strip())
                    break

        if not self._session_url:
            raise ConnectionError("MCP server did not provide a session endpoint")

        # Send initialize request (session_url is server-supplied → pin it too)
        init_req = _jsonrpc_request("initialize", {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "AgentForge", "version": "1.0.0"},
        })
        resp = await self._post(client, self._session_url, init_req)
        resp.raise_for_status()
        result = resp.json()

        # Send initialized notification
        notif = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        await self._post(client, self._session_url, notif)

        self._initialized = True
        return result.get("result", {})

    async def _initialize_streamable(self) -> dict:
        """Streamable HTTP transport: POST JSON-RPC directly to the URL."""
        self._session_url = self._url
        client = self._get_http()
        init_req = _jsonrpc_request("initialize", {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "AgentForge", "version": "1.0.0"},
        })
        resp = await self._post(client, self._session_url, init_req)
        resp.raise_for_status()

        result = self._parse_response(resp)

        # Send initialized notification
        notif = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        await self._post(client, self._session_url, notif)

        self._initialized = True
        return result.get("result", {})

    async def list_tools(self) -> list[dict]:
        """Send tools/list and return tool definitions."""
        if not self._session_url:
            await self.initialize()

        req = _jsonrpc_request("tools/list")
        client = self._get_http()
        resp = await self._post(client, self._session_url, req)  # type: ignore[arg-type]
        resp.raise_for_status()

        result = self._parse_response(resp)
        return result.get("result", {}).get("tools", [])

    async def call_tool(self, tool_name: str, arguments: dict) -> str:
        """Send tools/call and return the result content as a string."""
        if not self._session_url:
            await self.initialize()

        req = _jsonrpc_request("tools/call", {
            "name": tool_name,
            "arguments": arguments,
        })
        client = self._get_http()
        resp = await self._post(client, self._session_url, req)  # type: ignore[arg-type]
        resp.raise_for_status()

        result = self._parse_response(resp)

        # Check for JSON-RPC error
        if "error" in result:
            err = result["error"]
            return f"MCP Error: {err.get('message', 'Unknown error')}"

        # Extract content from result
        tool_result = result.get("result", {})
        content_items = tool_result.get("content", [])
        is_error = tool_result.get("isError", False)

        parts: list[str] = []
        for item in content_items:
            if item.get("type") == "text":
                parts.append(item.get("text", ""))
            elif item.get("type") == "image":
                parts.append(f"[Image: {item.get('mimeType', 'unknown')}]")
            elif item.get("type") == "resource":
                parts.append(f"[Resource: {item.get('uri', 'unknown')}]")
            else:
                parts.append(json.dumps(item))

        text = "\n".join(parts) if parts else "No content returned"
        if is_error:
            text = f"MCP Tool Error: {text}"
        return text

    def _resolve_url(self, endpoint: str) -> str:
        """Resolve a potentially relative URL against the base server URL."""
        if endpoint.startswith(("http://", "https://")):
            return endpoint
        # Relative URL — combine with base
        return urljoin(self._url, endpoint)

    def _parse_response(self, resp: httpx.Response) -> dict:
        """Parse JSON-RPC response, handling both JSON and SSE formats."""
        content_type = resp.headers.get("content-type", "")

        if "text/event-stream" in content_type:
            # Parse SSE response: find the last data line with JSON
            for line in resp.text.splitlines():
                data = _parse_sse_data(line)
                if data:
                    try:
                        return json.loads(data)
                    except json.JSONDecodeError:
                        continue
            raise ValueError("No valid JSON-RPC response in SSE stream")

        # Standard JSON response
        if len(resp.content) > _MAX_RESPONSE_BYTES:
            raise ValueError(f"MCP response too large (>{_MAX_RESPONSE_BYTES // 1024 // 1024}MB)")
        return resp.json()
