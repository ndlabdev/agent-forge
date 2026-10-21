"""What makes taking someone else's agent safe (docs/MARKETPLACE_PLAN.md MK0).

- A public name, never the account's full name, id or email.
- Tools: an install keeps only the tools the installer can use, and says
  which it left out (the publisher's own custom and MCP tools, tools that no
  longer exist).
- Approvals: an installed agent asks before every tool that acts outside —
  sends, writes, calls an API — whatever the publisher set. The installer can
  turn it off; they start safe.
"""

from __future__ import annotations

from typing import Any

# Built-in tools that act outside Heedpilot. Custom and MCP tools count too: we
# can't know what they do. Not here: tools that only read, or only make files
# and artifacts inside the run; the browser asks by itself before anything it
# can't take back (tools/browser.py).
EXTERNAL_ACTION_TOOLS = frozenset({
    "email_send", "slack_notify", "http_request", "google_sheets", "github", "s3_upload", "database_query",
})

DEFAULT_APPROVAL_TIMEOUT = 3600


def public_name(name: str | None) -> str:
    """How a person shows on public pages: first word and the last word's initial
    ("Long Dang Nguyen" → "Long N."), never more."""
    words = (name or "").split()
    if not words:
        return "Heedpilot user"
    if len(words) == 1:
        return words[0][:40]
    return f"{words[0][:40]} {words[-1][0].upper()}."


def shown_name(user) -> str:
    """A person on public pages: the public name they chose, else public_name(their name)."""
    return (getattr(user, "public_name", None) or "").strip() or public_name(getattr(user, "name", None))


def acts_outside(tool: str) -> bool:
    from app.tools.registry import ALL_TOOL_NAMES
    return tool in EXTERNAL_ACTION_TOOLS or tool not in ALL_TOOL_NAMES


async def available_tools(user_id: str, org_id: str | None = None) -> set[str]:
    """The tools an agent of *user_id* (in *org_id*) can use — the same scope a
    save is checked with. Load once per install, then split each agent's."""
    from app.core.org_scope import Scope
    from app.tools.registry import get_active_tool_names
    return await get_active_tool_names(Scope(user_id, org_id))


def split_tools(tools: list[str] | None, available: set[str]) -> tuple[list[str], list[str]]:
    """→ (the tools in *available*, the ones left out), keeping order."""
    tools = tools or []
    return [t for t in tools if t in available], [t for t in tools if t not in available]


def safe_approval_config(tools: list[str], existing: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """The approval config an installed agent starts with: every tool that acts
    outside asks first, plus whatever the source already asked about."""
    asked = [t for t in tools if acts_outside(t)]
    if existing and existing.get("enabled"):
        asked += [t for t in existing.get("tools") or [] if t in tools and t not in asked]
    if not asked:
        return None
    timeout = (existing or {}).get("timeout_seconds") or DEFAULT_APPROVAL_TIMEOUT
    return {"enabled": True, "tools": asked, "timeout_seconds": int(timeout)}
