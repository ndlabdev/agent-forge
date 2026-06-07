from typing import Any
from urllib.parse import urljoin, urlparse

from app.tools._http_helpers import format_http_response
from app.tools._ssrf import normalize_url, resolve_pinned, safe_async_client
from app.tools.base import Tool

_ALLOWED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}
_ALLOWED_SCHEMES = {"http", "https"}
_REQUEST_TIMEOUT = 20
_MAX_RESPONSE_BYTES = 5 * 1024 * 1024  # 5 MB
_MAX_REDIRECTS = 5

# Headers that agents must not set (security-sensitive)
_BLOCKED_HEADERS = {
    "host", "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto",
    "x-real-ip", "forwarded", "cf-connecting-ip",
}


class HttpRequestTool(Tool):
    name = "http_request"
    description = "Make an HTTP request to an API endpoint. For web pages, use web_scrape instead."
    input_schema = {
        "type": "object",
        "properties": {
            "method": {
                "type": "string",
                "enum": list(_ALLOWED_METHODS),
            },
            "url": {
                "type": "string",
            },
            "headers": {
                "type": "object",
            },
            "body": {
                "type": "object",
            },
            "params": {
                "type": "object",
            },
        },
        "required": ["method", "url"],
    }

    async def _run(
        self,
        method: str,
        url: str,
        headers: dict | None = None,
        body: dict | None = None,
        params: dict | None = None,
        **kwargs: Any,
    ) -> str:
        method = method.upper()
        if method not in _ALLOWED_METHODS:
            raise ValueError(f"Method '{method}' not allowed. Use: {', '.join(_ALLOWED_METHODS)}")

        url = normalize_url(url)
        parsed = urlparse(url)
        if parsed.scheme not in _ALLOWED_SCHEMES:
            raise ValueError(f"URL scheme '{parsed.scheme}' not allowed. Use http or https.")
        # Pin the connection to the validated IP (defeats DNS rebinding).
        pinned_url, host_header, extensions = await resolve_pinned(url)

        # Filter out security-sensitive headers
        req_headers = {
            k: v for k, v in (headers or {}).items()
            if k.lower() not in _BLOCKED_HEADERS
        }

        # Follow redirects manually — each hop validated against SSRF
        current_url = url
        current_pinned = pinned_url
        current_host = host_header
        current_ext = extensions
        # Only send body/params on the first request (not on redirect GETs)
        req_body = body
        req_params = params
        req_method = method

        async with safe_async_client(timeout=_REQUEST_TIMEOUT) as client:
            for _ in range(_MAX_REDIRECTS):
                hop_headers = {**req_headers, "Host": current_host}
                async with client.stream(req_method, current_pinned, headers=hop_headers, json=req_body, params=req_params, extensions=current_ext) as resp:
                    if 300 <= resp.status_code < 400:
                        location = resp.headers.get("location")
                        if not location:
                            raise ValueError(f"Redirect with no Location header (HTTP {resp.status_code})")
                        next_url = urljoin(current_url, location)
                        next_parsed = urlparse(next_url)
                        if next_parsed.scheme not in _ALLOWED_SCHEMES:
                            raise ValueError(f"Redirect to disallowed scheme: {next_parsed.scheme}")
                        current_pinned, current_host, current_ext = await resolve_pinned(next_url)
                        current_url = next_url
                        # Redirects follow as GET without body (RFC 7231)
                        req_method = "GET"
                        req_body = None
                        req_params = None
                        continue

                    content_length = resp.headers.get("content-length")
                    if content_length:
                        try:
                            cl = int(content_length)
                        except ValueError:
                            cl = 0
                        if cl > _MAX_RESPONSE_BYTES:
                            raise ValueError(f"Response too large ({cl} bytes). Max: {_MAX_RESPONSE_BYTES}.")

                    # Read with size limit
                    chunks: list[bytes] = []
                    total_size = 0
                    async for chunk in resp.aiter_bytes():
                        total_size += len(chunk)
                        if total_size > _MAX_RESPONSE_BYTES:
                            raise ValueError(f"Response too large (>{_MAX_RESPONSE_BYTES // 1024 // 1024}MB).")
                        chunks.append(chunk)
                    raw_body = b"".join(chunks)

                    resp_status = resp.status_code
                    resp_reason = resp.reason_phrase
                    resp_headers = dict(resp.headers)
                    break
            else:
                raise ValueError(f"Too many redirects (>{_MAX_REDIRECTS})")

        return format_http_response(resp_status, resp_reason, current_url, resp_headers, raw_body)
