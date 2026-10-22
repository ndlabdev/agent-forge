"""The names agents and models use for MCP tools.

``mcp_<handle>_<tool>``: *handle* is six random characters given to a server
when it is added and never changed, so renaming a server breaks nothing; the
tool part keeps only what every model provider accepts ([A-Za-z0-9_-]), and a
name that would pass 64 characters is cut and given a short hash so two tools
never share one. docs/MCP_SERVERS_PLAN.md §7.2.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import string

MAX_NAME = 64
PREFIX = "mcp_"
_ALPHABET = string.ascii_lowercase + string.digits
_UNSAFE = re.compile(r"[^A-Za-z0-9_-]+")
# What providers accept as a function name (Anthropic, OpenAI, Gemini).
VALID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def new_handle() -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(6))


def call_name(handle: str, tool: str) -> str:
    """The name a model calls *tool* of the server with *handle* by."""
    safe = _UNSAFE.sub("_", tool).strip("_") or "tool"
    name = f"{PREFIX}{handle}_{safe}"
    if len(name) <= MAX_NAME and safe == tool:
        return name
    # Changed or too long: a hash of the real name keeps it unique.
    digest = hashlib.sha256(tool.encode("utf-8")).hexdigest()[:6]
    room = MAX_NAME - len(PREFIX) - len(handle) - 1 - 7
    return f"{PREFIX}{handle}_{safe[:room]}_{digest}"


def is_mcp_name(name: str) -> bool:
    return name.startswith(PREFIX)
