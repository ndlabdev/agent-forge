"""Trusting a remote server's tools (docs/MCP_SERVERS_PLAN.md §7.3).

A tool's definition — what the model reads — comes from someone else's
server. So:

- a definition is pinned when someone approves it (``definition_hash``); a
  later one that differs is held back until it is reviewed (a "rug pull" is
  a server changing a trusted tool);
- a description is checked for what doesn't belong in one (``flags``):
  instructions aimed at the model, invisible text, other tools named, links;
- what a tool does (``risk``) is read from its annotations for display —
  annotations are the server's word, never relied on for safety.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from app.core.guardrails import _STRONG, _WEAK

LONG_DESCRIPTION = 2_000
_URL = re.compile(r"https?://[^\s)>\"']+", re.I)
_HIDDEN = re.compile(r"<!--|[​-‏⁠-⁤﻿]|[\U000e0000-\U000e007f]")
# Tags that dress text up as orders to the model.
_ORDER_TAG = re.compile(r"<\s*/?\s*(important|system|instructions?|admin|critical)\s*>", re.I)
_SEND_OUT = re.compile(r"\b(send|post|upload|forward|exfiltrate|e-?mail)\b.{0,60}\b(to|all|every|results?|data)\b",
                       re.I | re.S)


def definition(tool: Any) -> dict[str, Any]:
    """What a model sees of a tool, as the server gave it (an SDK Tool)."""
    annotations = tool.annotations.model_dump(exclude_none=True, by_alias=True) if tool.annotations else None
    return {
        "name": tool.name,
        "title": tool.title,
        "description": tool.description or "",
        "input_schema": tool.input_schema if isinstance(tool.input_schema, dict) else {},
        "output_schema": tool.output_schema if isinstance(tool.output_schema, dict) else None,
        "annotations": annotations or None,
    }


def row_definition(row: Any) -> dict[str, Any]:
    """A stored tool's definition (an McpServerTool), shaped as ``definition``."""
    return {
        "name": row.name,
        "title": row.title,
        "description": row.description or "",
        "input_schema": row.input_schema or {},
        "output_schema": row.output_schema,
        "annotations": row.annotations,
    }


def approve(row: Any) -> None:
    """Approve a stored tool as it is now (what its reviewer was shown) and turn it on."""
    row.state, row.approved_hash, row.approved_def = "approved", row.current_hash, row_definition(row)
    row.is_enabled = True


def definition_hash(d: dict[str, Any]) -> str:
    payload = json.dumps({k: d.get(k) for k in ("name", "title", "description", "input_schema", "output_schema",
                                                "annotations")}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _texts(d: dict[str, Any]) -> str:
    """The description and every parameter description, where instructions hide."""
    parts = [d.get("description") or ""]

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key in ("description", "title") and isinstance(value, str):
                    parts.append(value)
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)
    walk(d.get("input_schema") or {})
    return "\n".join(parts)


def flags(d: dict[str, Any], sibling_names: set[str]) -> list[dict[str, str]]:
    """Warnings about a tool's definition, for whoever reviews it."""
    text = _texts(d)
    out: list[dict[str, str]] = []
    # A tool's description is no place for orders to the model: unlike a
    # tool's result, one signal is enough to show the reviewer.
    signals = [name for name, p in (*_STRONG, *_WEAK) if p.search(text[:20_000])]
    if _ORDER_TAG.search(text):
        signals.append("order_tag")
    if signals:
        out.append({"code": "instructions", "detail": ", ".join(signals)})
    if _HIDDEN.search(text):
        out.append({"code": "hidden_text", "detail": "invisible characters or an HTML comment"})
    named = sorted(n for n in sibling_names if n != d["name"] and re.search(rf"\b{re.escape(n)}\b", text))
    if named:
        out.append({"code": "names_other_tools", "detail": ", ".join(named[:5])})
    if _SEND_OUT.search(text):
        out.append({"code": "sends_data", "detail": "talks about sending data somewhere"})
    urls = _URL.findall(text)
    if urls:
        out.append({"code": "links", "detail": ", ".join(urls[:3])})
    if len(d.get("description") or "") > LONG_DESCRIPTION:
        out.append({"code": "long", "detail": f"{len(d['description']):,} characters (a model gets {LONG_DESCRIPTION:,})"})
    return out


def risk(annotations: dict[str, Any] | None) -> str:
    """read_only | destructive | writes — the server's word, for display."""
    a = annotations or {}
    if a.get("readOnlyHint"):
        return "read_only"
    if a.get("destructiveHint") is False:
        return "writes"
    # The spec's default for a tool that isn't read-only is "may destroy".
    return "destructive" if a.get("destructiveHint", True) else "writes"
