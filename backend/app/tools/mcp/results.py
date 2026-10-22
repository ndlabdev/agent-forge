"""An MCP tool result as text for the model.

Text is kept as it is; structured content as JSON (when there is no text
saying the same); an image or audio as a short note (the model gets text);
a resource link as its name and URI; an embedded resource's text, cut. The
whole is bounded, and a failed call says so, for the model to correct itself.
"""

from __future__ import annotations

import json
from typing import Any

MAX_TEXT = 100_000
MAX_RESOURCE_TEXT = 20_000


def _size(b64: str | None) -> str:
    n = len(b64 or "") * 3 // 4
    return f"{n // 1024} KB" if n >= 1024 else f"{n} B"


def _item(item: Any) -> str:
    kind = getattr(item, "type", None)
    if kind == "text":
        return item.text or ""
    if kind == "image":
        return f"[Image: {item.mime_type}, {_size(item.data)}]"
    if kind == "audio":
        return f"[Audio: {item.mime_type}, {_size(item.data)}]"
    if kind == "resource_link":
        label = item.title or item.name or str(item.uri)
        return f"[Link: {label} — {item.uri}]"
    if kind == "resource":
        res = item.resource
        text = getattr(res, "text", None)
        if text is not None:
            return f"[Resource {res.uri}]\n{text[:MAX_RESOURCE_TEXT]}"
        return f"[Resource {res.uri}: {getattr(res, 'mime_type', None) or 'binary'}]"
    return json.dumps(item.model_dump(mode="json", exclude_none=True))[:2000]


def to_text(result: Any) -> str:
    """CallToolResult → the text the model sees."""
    parts = [_item(i) for i in (result.content or [])]
    structured = getattr(result, "structured_content", None)
    if structured is not None:
        dumped = json.dumps(structured, ensure_ascii=False)
        # Servers SHOULD send the same JSON as text too: don't say it twice.
        if not any(p.strip() == dumped for p in parts):
            parts.append(dumped)
    text = "\n".join(p for p in parts if p) or "No content returned"
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT] + f"\n[… cut: the result was {len(text):,} characters]"
    if getattr(result, "is_error", False):
        text = f"MCP tool error: {text}"
    return text
