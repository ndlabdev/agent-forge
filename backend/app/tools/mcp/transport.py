"""The network path of every MCP request: SSRF-checked, pinned, bounded.

The SDK sends its requests through an ``httpx2.AsyncClient`` we give it, so
each one — the first POST, an SSE stream, the session URL a legacy SSE server
hands back, a same-origin redirect — passes through ``PinnedTransport``:

- the host is resolved and checked (``check_ssrf``: no private, loopback,
  link-local or reserved address, except in DEBUG for local dev servers);
- the connection goes to that checked IP (no second lookup a DNS-rebinding
  attacker could answer differently), with Host and TLS SNI kept on the name;
- a response body larger than ``MAX_RESPONSE_BYTES`` is cut off with an error.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextvars import ContextVar

import httpx2

from app.tools._ssrf import check_ssrf

MAX_RESPONSE_BYTES = 5 * 1024 * 1024
CONNECT_TIMEOUT = 15.0
# A tool call may stream for a while; the whole call is bounded by the caller.
READ_TIMEOUT = 60.0


# The 401 / 403 answers seen on the current connection (tools/mcp/connection).
refusals: ContextVar[list[int] | None] = ContextVar("mcp_refusals", default=None)


class ResponseTooLarge(httpx2.TransportError):
    """The server sent more than MAX_RESPONSE_BYTES."""


class _Limited(httpx2.AsyncByteStream):
    def __init__(self, inner: httpx2.AsyncByteStream, limit: int, request: httpx2.Request) -> None:
        self._inner, self._limit, self._request = inner, limit, request

    async def __aiter__(self) -> AsyncIterator[bytes]:
        seen = 0
        async for chunk in self._inner:
            seen += len(chunk)
            if seen > self._limit:
                raise ResponseTooLarge(f"MCP response over {self._limit // (1024 * 1024)} MB", request=self._request)
            yield chunk

    async def aclose(self) -> None:
        await self._inner.aclose()


class PinnedTransport(httpx2.AsyncHTTPTransport):
    def __init__(self, *, allow_private: bool | None = None, max_bytes: int = MAX_RESPONSE_BYTES) -> None:
        from app.tools._ssrf import _SSL_VERIFY
        super().__init__(verify=_SSL_VERIFY, trust_env=False)
        self._allow_private = allow_private
        self._max_bytes = max_bytes

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        url = request.url
        if url.scheme not in ("http", "https"):
            raise httpx2.UnsupportedProtocol(f"Unsupported scheme {url.scheme!r}", request=request)
        host = url.host
        try:
            ip = await check_ssrf(str(url), allow_private=self._allow_private)
        except ValueError as exc:
            raise httpx2.ConnectError(str(exc), request=request) from exc
        request.headers["Host"] = f"{host}:{url.port}" if url.port else host
        request.url = url.copy_with(host=ip)
        request.extensions = {**request.extensions, "sni_hostname": host}
        response = await super().handle_async_request(request)
        if response.status_code in (401, 403) and (seen := refusals.get()) is not None:
            seen.append(response.status_code)
        response.stream = _Limited(response.stream, self._max_bytes, request)
        return response


def http_client(headers: dict[str, str] | None = None, *, allow_private: bool | None = None,
                read_timeout: float = READ_TIMEOUT) -> httpx2.AsyncClient:
    """An httpx2 client for one MCP server: pinned transport, its headers, no
    redirects of its own (the SDK follows same-origin ones through us)."""
    return httpx2.AsyncClient(
        transport=PinnedTransport(allow_private=allow_private),
        headers=headers or {},
        timeout=httpx2.Timeout(CONNECT_TIMEOUT, read=read_timeout),
        follow_redirects=False,
        trust_env=False,
    )
