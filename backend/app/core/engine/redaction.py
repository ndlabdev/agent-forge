"""What of a tool call is stored and shown to people: credentials redacted, and
the parts a tool hides (the browser: text typed into password fields)."""
from typing import Any

_SENSITIVE_KEYS = {
    "authorization", "api_key", "api-key", "apikey",
    "token", "access_token", "refresh_token", "bearer",
    "secret", "client_secret", "private_key",
    "password", "passwd", "credentials",
    "cookie", "session_token", "session_key", "x-api-key",
    "connection_string", "database_url", "db_url",
    "auth_token", "x-auth-token",
    # Built-in tools that take a credential as an argument: a Slack incoming
    # webhook posts for whoever has it, a service account key holds a private
    # key, a presigned URL writes to the bucket until it expires.
    "webhook_url", "service_account_key", "presigned_url",
}


def _sanitize_value(value: Any) -> Any:
    if isinstance(value, dict):
        return _sanitize_tool_input(value)
    if isinstance(value, list):
        return [_sanitize_value(v) for v in value]
    return value


def _sanitize_tool_input(input_data: dict) -> dict:
    """Redact sensitive values from tool inputs before storage (in nested
    objects and lists too)."""
    return {
        key: "***REDACTED***" if key.lower() in _SENSITIVE_KEYS else _sanitize_value(value)
        for key, value in input_data.items()
    }


def _shown_input(tool: Any, tool_input: dict, why: str | None = None) -> dict:
    """A tool call as stored / shown to people: the tool may hide parts
    (the browser hides text typed into password fields)."""
    redact = getattr(tool, "redact_input", None)
    shown = redact(tool_input) if redact else tool_input
    return {"why": why, **shown} if why else shown
