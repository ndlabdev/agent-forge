"""Opening an MCP client to a server, whatever generation it speaks.

The SDK's ``Client`` (mode "auto") handles the protocol: a 2026-07-28 server
is probed with ``server/discover``; an earlier one falls back to the
``initialize`` handshake (and its session). What it doesn't choose is the
transport: Streamable HTTP is tried first; a server that answers it as a
legacy HTTP+SSE server would (no such method / endpoint) is then tried over
SSE — and remembered, so the next call goes straight there.

Errors come out as ``McpConnectError`` with a ``reason`` the app can show:
unreachable | blocked | auth | not_mcp | protocol | timeout | too_large.
"""

from __future__ import annotations

import re
import time
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from typing import Any

import anyio
import httpx2
from mcp import types
from mcp.client.client import Client
from mcp.client.sse import sse_client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import MCPError

from app.tools.mcp.transport import ResponseTooLarge, http_client, refusals

CLIENT_INFO = types.Implementation(name="Heedpilot", version="1.0")
STREAMABLE, SSE = "streamable_http", "sse"
# A server's discover result, reused for this long (or its own ttl) so a call
# doesn't probe first: {url: (result, expires_at)}. Per process; bounded.
_DISCOVER_CACHE: dict[str, tuple[types.DiscoverResult, float]] = {}
_DISCOVER_MAX = 500
_DISCOVER_TTL = 300.0


class McpConnectError(Exception):
    def __init__(self, reason: str, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.reason, self.message, self.status = reason, message, status


@dataclass
class Connected:
    client: Client
    transport: str
    protocol_version: str | None


_URL = re.compile(r"(https?://)(?:[^/\s@]+@)?([^/\s?#]+)([^\s?#]*)[^\s]*")
_TOKENISH = re.compile(r"[A-Za-z0-9_\-]{24,}")


def _redact(text: str) -> str:
    """A server's or library's error text, safe to keep and show: URLs lose
    their credentials and query (keys often travel there), long token-like
    strings are hidden."""
    text = _URL.sub(lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}", text)
    return _TOKENISH.sub("•••", text)[:300]


def _leaf(exc: BaseException) -> BaseException:
    """The real error inside the task groups the SDK runs in."""
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:  # noqa: F821 — builtin (3.11+)
        exc = exc.exceptions[0]
    return exc


def classify(exc: BaseException) -> McpConnectError:
    err = _classify(exc)
    # The SDK turns a 401 / 403 on Streamable HTTP into a generic JSON-RPC
    # error: what the transport saw says what it was (an expired or refused token).
    seen = refusals.get()
    if seen and err.reason in ("protocol", "not_mcp"):
        return McpConnectError("auth", f"The server refused the credentials ({seen[-1]})", seen[-1])
    return err


def _classify(exc: BaseException) -> McpConnectError:
    exc = _leaf(exc)
    if isinstance(exc, McpConnectError):
        return exc
    if isinstance(exc, ResponseTooLarge):
        return McpConnectError("too_large", str(exc))
    if isinstance(exc, TimeoutError | httpx2.TimeoutException):
        return McpConnectError("timeout", "The server didn't answer in time")
    if isinstance(exc, httpx2.ConnectError) and "Blocked" in str(exc):
        return McpConnectError("blocked", "That address is private or internal — it can't be used")
    if isinstance(exc, httpx2.HTTPStatusError):
        code = exc.response.status_code
        if code in (401, 403):
            return McpConnectError("auth", f"The server refused the credentials ({code})", code)
        return McpConnectError("not_mcp", f"The server answered {code} — it doesn't look like an MCP endpoint", code)
    if isinstance(exc, httpx2.ConnectError | httpx2.NetworkError):
        return McpConnectError("unreachable", "Couldn't reach the server")
    if isinstance(exc, MCPError):
        return McpConnectError("protocol", _redact(f"MCP error: {exc}"))
    return McpConnectError("protocol", _redact(f"{type(exc).__name__}: {exc}"))


def _cached_discover(url: str) -> types.DiscoverResult | None:
    hit = _DISCOVER_CACHE.get(url)
    if hit and hit[1] > time.monotonic():
        return hit[0]
    _DISCOVER_CACHE.pop(url, None)
    return None


def _remember_discover(url: str, client: Client) -> None:
    result = getattr(client.session, "discover_result", None)
    if result is None:
        return
    ttl = min((result.ttl_ms or 0) / 1000 or _DISCOVER_TTL, _DISCOVER_TTL)
    if len(_DISCOVER_CACHE) >= _DISCOVER_MAX:
        _DISCOVER_CACHE.pop(next(iter(_DISCOVER_CACHE)))
    _DISCOVER_CACHE[url] = (result, time.monotonic() + ttl)


@asynccontextmanager
async def _open(url: str, headers: dict[str, str], transport: str, read_timeout: float) -> AsyncIterator[Connected]:
    if transport == SSE:
        def factory(headers: dict[str, Any] | None = None, timeout: Any = None, auth: Any = None) -> httpx2.AsyncClient:
            return http_client({**(headers or {})}, read_timeout=read_timeout)
        stream = sse_client(url, headers=headers, timeout=15, sse_read_timeout=read_timeout, httpx_client_factory=factory)
        async with Client(stream, client_info=CLIENT_INFO, read_timeout_seconds=read_timeout) as client:
            yield Connected(client, SSE, client.protocol_version)
        return
    async with http_client(headers, read_timeout=read_timeout) as hc:
        stream = streamable_http_client(url, http_client=hc, max_sse_event_size=1024 * 1024)
        async with Client(stream, client_info=CLIENT_INFO, read_timeout_seconds=read_timeout,
                          prior_discover=_cached_discover(url)) as client:
            _remember_discover(url, client)
            yield Connected(client, STREAMABLE, client.protocol_version)


@asynccontextmanager
async def connect(url: str, headers: dict[str, str], *, transport: str | None = None,
                  read_timeout: float = 60.0) -> AsyncIterator[Connected]:
    """An open client to *url*. *transport*: what the server was found to
    speak before (None / "auto": find out). The caller bounds the whole of it
    (``anyio.fail_after`` around the ``async with``): cancel scopes must nest,
    so nothing here opens one that would outlive the client's own."""
    order = [SSE] if transport == SSE else [STREAMABLE, SSE] if transport in (None, "auto") else [STREAMABLE]
    refusals.set([])  # this connection's (the SDK's tasks see the same list)
    first: McpConnectError | None = None
    for kind in order:
        stack = AsyncExitStack()
        try:
            conn = await stack.enter_async_context(_open(url, headers, kind, read_timeout))
        except BaseException as exc:  # noqa: BLE001 — SDK errors arrive in exception groups
            if isinstance(_leaf(exc), anyio.get_cancelled_exc_class()):
                raise
            err = classify(exc)
            first = first or err
            # Only "it doesn't speak this transport" is worth trying the other.
            if err.reason not in ("not_mcp", "protocol"):
                raise err from None
            continue
        async with stack:
            yield conn
        return
    # It answered, on every transport, but not as an MCP server would.
    if refusals.get():
        raise McpConnectError("auth", f"The server refused the credentials ({refusals.get()[-1]})", refusals.get()[-1])
    raise McpConnectError("not_mcp", "It answered, but not as an MCP server",
                          first.status if first else None)
