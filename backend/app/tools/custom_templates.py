"""What a custom tool's request is made of, and the rules on it — one place
for saving it (api/v1/custom_tools.py) and running it
(tools/custom_tool_executor.py). docs/CUSTOM_TOOLS_PLAN.md CT0.

A template value may hold ``{{name}}`` placeholders:

- a **parameter** when ``name`` is one of the input schema's properties —
  the model fills it in;
- otherwise a **secret** — taken from Secrets of the tool's scope at each
  call; it must exist (a blank credential is never sent).

The URL's scheme and host are fixed text: a parameter there would let
whatever the model reads choose where the request (and its credentials) go.
"""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urlsplit

PLACEHOLDER = re.compile(r"\{\{(\w{1,100})\}\}")
# A value that is one placeholder and nothing else: it keeps its value's type in a JSON body.
WHOLE = re.compile(r"^\{\{(\w{1,100})\}\}$")

MAX_BODY_BYTES = 32 * 1024
MAX_SCHEMA_BYTES = 32 * 1024
MAX_TEST_PAYLOAD_BYTES = 16 * 1024
MAX_PARAMS = 50
MAX_HEADERS = 30
MAX_QUERY = 30
MAX_HEADER_VALUE = 4000
MAX_QUERY_VALUE = 2000
# An HTTP field name (RFC 9110 token).
HEADER_NAME = re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]{1,100}$")
# Set by the connection itself, or spoofing where a request comes from.
BLOCKED_HEADERS = frozenset({
    "host", "content-length", "transfer-encoding", "connection",
    "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "x-real-ip", "forwarded", "cf-connecting-ip",
})


def _strings(node: Any) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        return [s for v in node.values() for s in _strings(v)]
    if isinstance(node, list):
        return [s for v in node for s in _strings(v)]
    return []


def placeholders(url: str, headers: dict | None, query: dict | None, body: Any, auth: dict | None = None) -> set[str]:
    return {n for s in (url, *_strings(headers), *_strings(query), *_strings(body), *_strings(auth))
            for n in PLACEHOLDER.findall(s)}


def params_of(schema: dict | None) -> set[str]:
    props = (schema or {}).get("properties")
    return set(props) if isinstance(props, dict) else set()


def host_problem(url: str) -> str | None:
    """Why *url*'s fixed part isn't usable, or None."""
    if not url.startswith(("http://", "https://")):
        return "The URL must start with http:// or https://"
    head = url.split("://", 1)[1].split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    if "{{" in head or "}}" in head:
        return "The URL's host can't have a placeholder — only its path and query can"
    try:
        parts = urlsplit(url)
    except ValueError:
        return "The URL isn't valid"
    if not parts.hostname:
        return "The URL has no host"
    if parts.username or parts.password:
        return "Put credentials in Authentication, not in the URL"
    return None


def risk(method: str) -> str:
    """read_only | writes | destructive — what its method says it does."""
    method = (method or "GET").upper()
    if method == "GET":
        return "read_only"
    return "destructive" if method == "DELETE" else "writes"


def size(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False)) if value is not None else 0
