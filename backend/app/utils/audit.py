"""The account's security log (docs/SETTINGS_PLAN.md S2).

- record_audit(): one event, with the real client address (behind trusted
  proxies) and the user agent.
- KINDS: every `action` recorded — its group, label, icon and tone. A test
  keeps it whole: every `record_audit(…, "action", …)` in the code is here.
"""

import logging
from dataclasses import dataclass

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog

logger = logging.getLogger(__name__)

GROUPS = {
    "security": "Security",
    "signin": "Sign-ins",
    "tools": "Tools",
    "agents": "Agents",
    "prompts": "Prompts",
    "org": "Organization",
}


@dataclass(frozen=True)
class Kind:
    group: str
    label: str
    icon: str
    tone: str  # error | warning | success | info | neutral


def _k(group: str, label: str, icon: str, tone: str = "neutral") -> Kind:
    return Kind(group, label, icon, tone)


KINDS: dict[str, Kind] = {
    # Security: who can get in, and the keys and secrets your agents hold.
    "login_failed": _k("security", "Failed sign-in", "i-lucide-shield-alert", "error"),
    "password_changed": _k("security", "Password changed", "i-lucide-key", "warning"),
    "sessions_revoked": _k("security", "Signed out everywhere", "i-lucide-log-out", "warning"),
    "session_revoked": _k("security", "Signed out a device", "i-lucide-log-out", "warning"),
    "2fa_enabled": _k("security", "Two-factor turned on", "i-lucide-shield-check", "success"),
    "2fa_disabled": _k("security", "Two-factor turned off", "i-lucide-shield-off", "warning"),
    "api_key_created": _k("security", "Model provider key added", "i-lucide-key-round", "info"),
    "api_key_revoked": _k("security", "Model provider key removed", "i-lucide-key-round", "neutral"),
    "platform_key.created": _k("security", "Heedpilot API key created", "i-lucide-terminal", "info"),
    "platform_key.rotated": _k("security", "Heedpilot API key rotated", "i-lucide-terminal", "info"),
    "platform_key.revoked": _k("security", "Heedpilot API key revoked", "i-lucide-terminal", "neutral"),
    "secret.created": _k("security", "Secret added", "i-lucide-lock-keyhole", "info"),
    "secret.updated": _k("security", "Secret value changed", "i-lucide-lock-keyhole", "info"),
    "secret.deleted": _k("security", "Secret deleted", "i-lucide-lock-keyhole", "neutral"),
    # Sign-ins
    "login": _k("signin", "Signed in", "i-lucide-log-in", "success"),
    "register": _k("signin", "Account created", "i-lucide-user-plus", "info"),
    # Tools: what agents may call, and without asking
    "custom_tool.created": _k("tools", "Custom tool created", "i-lucide-wrench", "info"),
    "custom_tool.updated": _k("tools", "Custom tool changed", "i-lucide-wrench"),
    "custom_tool.deleted": _k("tools", "Custom tool deleted", "i-lucide-wrench"),
    "custom_tool.runs_without_asking": _k("tools", "Custom tool runs without asking", "i-lucide-shield-off", "warning"),
    "mcp_server.signed_in": _k("tools", "Signed in to an MCP server", "i-lucide-server", "info"),
    "mcp_server.signed_out": _k("tools", "Signed out of an MCP server", "i-lucide-server"),
    "mcp_server.deleted": _k("tools", "MCP server removed", "i-lucide-server"),
    "mcp_tool.approved": _k("tools", "MCP tool approved", "i-lucide-shield-check", "info"),
    "mcp_tool.runs_without_asking": _k("tools", "MCP tool runs without asking", "i-lucide-shield-off", "warning"),
    # Agents: their memory and guardrails
    "agent_memory_settings_updated": _k("agents", "Memory settings changed", "i-lucide-brain"),
    "agent_memory_cleared": _k("agents", "Memory cleared", "i-lucide-brain", "warning"),
    "agent_memory_person_forgotten": _k("agents", "A person forgotten", "i-lucide-user-x", "warning"),
    "agent_guardrails_updated": _k("agents", "Guardrails changed", "i-lucide-shield"),
    "org_guardrails_updated": _k("org", "Organization's minimum guardrails changed", "i-lucide-shield"),
    "guardrail_blocked": _k("agents", "A guardrail blocked a run", "i-lucide-shield-x", "warning"),
    # Prompts
    "prompt.released": _k("prompts", "Prompt version released", "i-lucide-file-text", "info"),
    "prompt.deleted": _k("prompts", "Prompt deleted", "i-lucide-file-x"),
    # Organization
    "org_ownership_transferred": _k("org", "Organization handed over", "i-lucide-building-2", "warning"),
    "org_deleted": _k("org", "Organization deleted", "i-lucide-building-2", "warning"),
}

_UNKNOWN = Kind("security", "", "i-lucide-activity", "neutral")


def kind_of(action: str) -> Kind:
    """A kind not in the catalogue (an old row) is shown under Security, by its name."""
    return KINDS.get(action) or Kind(_UNKNOWN.group, action, _UNKNOWN.icon, _UNKNOWN.tone)


def actions_in(group: str) -> list[str]:
    return [a for a, k in KINDS.items() if k.group == group]


async def record_audit(
    db: AsyncSession,
    user_id: str,
    action: str,
    request: Request | None = None,
    details: str | None = None,
) -> None:
    """Record a security event in the audit log.

    Args:
        db: Database session.
        user_id: The user performing the action.
        action: Event type, one of KINDS (e.g. 'login', 'password_changed').
        request: Optional FastAPI request for the client address and user agent.
        details: Optional extra context.
    """
    ip_address = None
    user_agent = None

    if request:
        from app.core.rate_limit import client_ip
        ip_address = client_ip(request)
        user_agent = (request.headers.get("user-agent") or "")[:500] or None

    entry = AuditLog(
        user_id=user_id,
        action=action,
        ip_address=ip_address,
        user_agent=user_agent,
        details=details,
    )
    db.add(entry)
    await db.flush()
