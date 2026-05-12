"""Shared constants and helpers for HTTP-based tools."""

import json

IMPORTANT_RESPONSE_HEADERS = {"content-type", "x-request-id", "x-ratelimit-remaining"}


def format_http_response(
    status_code: int,
    reason: str,
    url: str,
    headers: dict[str, str],
    raw_body: bytes,
) -> str:
    """Format an HTTP response for tool output. Compact JSON (no indent) to
    minimise tokens — Claude handles compact JSON fine and a typical API
    response shrinks 30-50% vs indent=2.
    """
    try:
        body = json.dumps(json.loads(raw_body), separators=(",", ":"), ensure_ascii=False)
    except Exception:
        body = raw_body.decode("utf-8", errors="replace")

    important = {
        k: v for k, v in headers.items()
        if k.lower() in IMPORTANT_RESPONSE_HEADERS
    }

    lines = [f"{status_code} {reason} {url}"]
    if important:
        lines.append(json.dumps(important, separators=(",", ":")))
    lines.append(body)

    return "\n".join(lines)
