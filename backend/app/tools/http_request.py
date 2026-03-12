import json
from typing import Any
from urllib.parse import urlparse

import httpx

from app.tools._ssrf import check_ssrf
from app.tools.base import Tool

_ALLOWED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}
_ALLOWED_SCHEMES = {"http", "https"}
_REQUEST_TIMEOUT = 20


class HttpRequestTool(Tool):
    name = "http_request"
    description = (
        "Make an HTTP request to an external API. "
        "For web pages, use web_scrape instead."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "method": {
                "type": "string",
                "enum": list(_ALLOWED_METHODS),
            },
            "url": {
                "type": "string",
                "description": "Full URL",
            },
            "headers": {
                "type": "object",
                "description": "Request headers",
            },
            "body": {
                "type": "object",
                "description": "JSON request body",
            },
            "params": {
                "type": "object",
                "description": "URL query parameters",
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

        parsed = urlparse(url)
        if parsed.scheme not in _ALLOWED_SCHEMES:
            raise ValueError(f"URL scheme '{parsed.scheme}' not allowed. Use http or https.")
        resolved_ip = await check_ssrf(url)

        # Connect to the pre-resolved IP to prevent DNS rebinding attacks.
        # Replace hostname with resolved IP in URL and set Host header explicitly.
        safe_url = parsed._replace(netloc=f"{resolved_ip}:{parsed.port}" if parsed.port else resolved_ip).geturl()
        req_headers = dict(headers or {})
        req_headers.setdefault("Host", parsed.hostname)

        async with httpx.AsyncClient(timeout=_REQUEST_TIMEOUT, follow_redirects=False) as client:
            resp = await client.request(
                method=method,
                url=safe_url,
                headers=req_headers,
                json=body,
                params=params,
            )

        # Inform LLM about redirects (not followed for SSRF safety)
        if 300 <= resp.status_code < 400:
            location = resp.headers.get("location", "unknown")
            return (
                f"Status: {resp.status_code} {resp.reason_phrase}\n"
                f"Redirect to: {location}\n\n"
                f"Redirects are not followed for security. "
                f"Make a new request to the redirect URL if needed."
            )

        # Try to parse response body as JSON for readability
        try:
            resp_body = json.dumps(resp.json(), indent=2, ensure_ascii=False)
        except Exception:
            resp_body = resp.text

        # Include relevant response headers
        important_headers = {
            k: v for k, v in resp.headers.items()
            if k.lower() in {"content-type", "x-request-id", "x-ratelimit-remaining"}
        }

        lines = [
            f"Status: {resp.status_code} {resp.reason_phrase}",
            f"URL: {url}",
        ]
        if important_headers:
            lines.append(f"Headers: {json.dumps(important_headers)}")
        lines.append(f"\nBody:\n{resp_body}")

        return "\n".join(lines)
