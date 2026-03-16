"""Shared constants and helpers for HTTP-based tools."""

import json

# Headers included in formatted tool responses
IMPORTANT_RESPONSE_HEADERS = {"content-type", "x-request-id", "x-ratelimit-remaining"}


def format_http_response(
    status_code: int,
    reason: str,
    url: str,
    headers: dict[str, str],
    raw_body: bytes,
) -> str:
    """Format an HTTP response into a human-readable string for tool output."""
    try:
        body = json.dumps(json.loads(raw_body), indent=2, ensure_ascii=False)
    except Exception:
        body = raw_body.decode("utf-8", errors="replace")

    important = {
        k: v for k, v in headers.items()
        if k.lower() in IMPORTANT_RESPONSE_HEADERS
    }

    lines = [
        f"Status: {status_code} {reason}",
        f"URL: {url}",
    ]
    if important:
        lines.append(f"Headers: {json.dumps(important)}")
    lines.append(f"\nBody:\n{body}")

    return "\n".join(lines)
