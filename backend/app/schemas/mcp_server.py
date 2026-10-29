from datetime import datetime
from typing import Any

import re

from pydantic import BaseModel, Field, field_validator

# "auto": found out on the first connection (tools/mcp/connection.py).
_ALLOWED_TRANSPORTS = {"auto", "sse", "streamable_http"}
# An HTTP field name (RFC 9110 token).
_HEADER_NAME = re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]{1,100}$")
_ALLOWED_AUTH_TYPES = {"none", "bearer", "api_key", "basic", "oauth"}

MCP_SERVER_LIMITS = {"free": 3, "pro": 10, "business": 25}

_MAX_HEADER_KEY_LEN = 100
_MAX_HEADER_VALUE_LEN = 4000
_MAX_AUTH_CONFIG_KEY_LEN = 50
_MAX_AUTH_CONFIG_VALUE_LEN = 4000


def _validate_headers(v: dict[str, str]) -> dict[str, str]:
    from app.tools.mcp.headers import is_reserved
    _validate_str_dict(v, 20, _MAX_HEADER_KEY_LEN, _MAX_HEADER_VALUE_LEN, "headers")
    for key, val in v.items():
        if not _HEADER_NAME.match(key):
            raise ValueError(f"'{key[:100]}' isn't a valid header name")
        if is_reserved(key):
            raise ValueError(f"'{key}' is set by the MCP connection itself")
        if "\r" in val or "\n" in val:
            raise ValueError(f"The value of '{key}' can't contain line breaks")
    return v


def _validate_str_dict(
    v: dict[str, str], max_items: int, max_key_len: int, max_val_len: int, label: str,
) -> dict[str, str]:
    if len(v) > max_items:
        raise ValueError(f"Maximum {max_items} {label} allowed")
    for key, val in v.items():
        if not isinstance(key, str) or not isinstance(val, str):
            raise ValueError(f"All {label} keys and values must be strings")
        if len(key) > max_key_len:
            raise ValueError(f"{label} key exceeds maximum length of {max_key_len}")
        if len(val) > max_val_len:
            raise ValueError(f"{label} value exceeds maximum length of {max_val_len}")
    return v


class McpToolOn(BaseModel):
    """A tool to turn on as it is added: by its definition's hash as the
    person saw it (``POST /probe``) — a tool that differs by then stays off."""
    name: str = Field(min_length=1, max_length=200)
    hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class McpServerCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    url: str = Field(min_length=1, max_length=2000)
    transport: str = Field(default="auto", min_length=1, max_length=20)
    auth_type: str | None = Field(default=None, max_length=20)
    auth_config: dict[str, str] | None = None
    headers: dict[str, str] = Field(default_factory=dict)
    org_server: bool = False
    # Given: its tools are discovered as it is added, and these turned on.
    tools_on: list[McpToolOn] | None = Field(default=None, max_length=500)

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        if not v.startswith(("http://", "https://")):
            raise ValueError("URL must start with http:// or https://")
        return v

    @field_validator("transport")
    @classmethod
    def validate_transport(cls, v: str) -> str:
        if v not in _ALLOWED_TRANSPORTS:
            raise ValueError(f"transport must be one of: {', '.join(sorted(_ALLOWED_TRANSPORTS))}")
        return v

    @field_validator("auth_type")
    @classmethod
    def validate_auth_type(cls, v: str | None) -> str | None:
        if v is not None and v not in _ALLOWED_AUTH_TYPES:
            raise ValueError(f"auth_type must be one of: {', '.join(sorted(_ALLOWED_AUTH_TYPES))}")
        return v

    @field_validator("headers")
    @classmethod
    def validate_headers(cls, v: dict[str, str]) -> dict[str, str]:
        return _validate_headers(v)

    @field_validator("auth_config")
    @classmethod
    def validate_auth_config(cls, v: dict[str, str] | None) -> dict[str, str] | None:
        if v is None:
            return v
        return _validate_str_dict(v, 10, _MAX_AUTH_CONFIG_KEY_LEN, _MAX_AUTH_CONFIG_VALUE_LEN, "auth_config")


class McpProbeRequest(BaseModel):
    """A server checked before it is saved: what the add form has so far."""
    url: str = Field(min_length=1, max_length=2000)
    auth_type: str | None = Field(default=None, max_length=20)
    auth_config: dict[str, str] | None = None
    headers: dict[str, str] = Field(default_factory=dict)
    # The organization's: {{SECRET}} values are its secrets (else yours).
    org_server: bool = False

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        if not v.startswith(("http://", "https://")):
            raise ValueError("URL must start with http:// or https://")
        return v

    @field_validator("auth_type")
    @classmethod
    def validate_auth_type(cls, v: str | None) -> str | None:
        if v is not None and v not in _ALLOWED_AUTH_TYPES:
            raise ValueError(f"auth_type must be one of: {', '.join(sorted(_ALLOWED_AUTH_TYPES))}")
        return v

    @field_validator("headers")
    @classmethod
    def validate_headers(cls, v: dict[str, str]) -> dict[str, str]:
        return _validate_headers(v)

    @field_validator("auth_config")
    @classmethod
    def validate_auth_config(cls, v: dict[str, str] | None) -> dict[str, str] | None:
        if v is None:
            return v
        return _validate_str_dict(v, 10, _MAX_AUTH_CONFIG_KEY_LEN, _MAX_AUTH_CONFIG_VALUE_LEN, "auth_config")


class McpServerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    url: str | None = Field(default=None, min_length=1, max_length=2000)
    transport: str | None = Field(default=None, min_length=1, max_length=20)
    auth_type: str | None = Field(default=None, max_length=20)
    auth_config: dict[str, str] | None = None
    headers: dict[str, str] | None = None
    # The saved headers to keep (their values are never sent back): given,
    # the headers become these plus ``headers``; left out, ``headers``
    # replaces them all.
    headers_keep: list[str] | None = Field(default=None, max_length=20)

    @field_validator("headers_keep")
    @classmethod
    def validate_headers_keep(cls, v: list[str] | None) -> list[str] | None:
        if v is not None and any(not isinstance(n, str) or not 1 <= len(n) <= _MAX_HEADER_KEY_LEN for n in v):
            raise ValueError("headers_keep holds header names")
        return v

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str | None) -> str | None:
        if v is not None and not v.startswith(("http://", "https://")):
            raise ValueError("URL must start with http:// or https://")
        return v

    @field_validator("transport")
    @classmethod
    def validate_transport(cls, v: str | None) -> str | None:
        if v is not None and v not in _ALLOWED_TRANSPORTS:
            raise ValueError(f"transport must be one of: {', '.join(sorted(_ALLOWED_TRANSPORTS))}")
        return v

    @field_validator("auth_type")
    @classmethod
    def validate_auth_type(cls, v: str | None) -> str | None:
        if v is not None and v not in _ALLOWED_AUTH_TYPES:
            raise ValueError(f"auth_type must be one of: {', '.join(sorted(_ALLOWED_AUTH_TYPES))}")
        return v

    @field_validator("headers")
    @classmethod
    def validate_headers(cls, v: dict[str, str] | None) -> dict[str, str] | None:
        # None: the headers stay as they are; a dict: they are replaced.
        if v is None:
            return v
        return _validate_headers(v)

    @field_validator("auth_config")
    @classmethod
    def validate_auth_config(cls, v: dict[str, str] | None) -> dict[str, str] | None:
        if v is None:
            return v
        return _validate_str_dict(v, 10, _MAX_AUTH_CONFIG_KEY_LEN, _MAX_AUTH_CONFIG_VALUE_LEN, "auth_config")


class McpServerOut(BaseModel):
    id: str
    user_id: str
    org_id: str | None = None
    name: str
    url: str
    # Connected from the Apps page: its key in tools/mcp/directory.yaml.
    app_key: str | None = None
    handle: str = ""
    transport: str
    protocol_version: str | None = None
    auth_type: str | None = None
    has_auth: bool = False
    is_active: bool
    last_discovered_at: datetime | None = None
    last_error: str | None = None
    # Tools on (approved and enabled) — what its agents can use.
    tool_count: int = 0
    # Of the tools it offers: all, on and asking first, new (never turned on),
    # changed while on (held back until reviewed).
    tools_total: int = 0
    tools_asking: int = 0
    tools_new: int = 0
    tools_changed: int = 0
    # needs_sign_in | error | not_checked | tools_changed | connected (tools/mcp/health.status).
    status: str = "not_checked"
    needs_sign_in: bool = False
    # Live agents of its scope that have one of its tools.
    used_by: int = 0
    last_checked_at: datetime | None = None
    last_ok_at: datetime | None = None
    oauth_signed_in_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class McpServerDetailOut(McpServerOut):
    # Names only: their values are secret (stored encrypted, never sent back).
    header_names: list[str] = Field(default_factory=list)
    # The secret each header (or "auth") takes its value from — its name.
    secret_refs: dict[str, str] = Field(default_factory=dict)
    oauth_signed_in_by_name: str | None = None


class McpOAuthFinish(BaseModel):
    """What the sign-in page sent the person back with."""
    state: str = Field(min_length=10, max_length=200)
    code: str = Field(min_length=1, max_length=4000)
    iss: str | None = Field(default=None, max_length=500)


class McpServerToolOut(BaseModel):
    id: str
    server_id: str
    name: str
    call_name: str = ""
    title: str | None = None
    description: str | None = None
    input_schema: dict[str, Any]
    output_schema: dict[str, Any] | None = None
    # The server's word on what it does (untrusted) and, from it, for display:
    # read_only | writes | destructive.
    annotations: dict[str, Any] | None = None
    risk: str = "destructive"
    # new | approved | changed | gone (tools/mcp/trust.py); only an approved,
    # enabled tool reaches a run.
    state: str = "approved"
    flags: list[dict[str, str]] = Field(default_factory=list)
    ask_before: bool = True
    is_enabled: bool
    # Its definition now, hashed: turning it on approves this one (POST …/tools/apply).
    current_hash: str | None = None
    # A changed tool: the definition that was approved (trust.row_definition),
    # to review against — None when it wasn't kept.
    approved_definition: dict[str, Any] | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class McpToolChoice(BaseModel):
    """One tool as the person chose it on a list they were shown (the Apps
    page after signing in): on (approving the definition they saw, by its
    hash) or off, and whether it asks first."""
    id: str = Field(min_length=1, max_length=64)
    hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    on: bool
    ask_before: bool = True


class McpToolChoices(BaseModel):
    tools: list[McpToolChoice] = Field(min_length=1, max_length=300)


class McpToolToggle(BaseModel):
    # True approves its definition as it is now (a new or changed tool).
    is_enabled: bool | None = None
    # False: whoever manages the server says it only reads — agents run it without asking.
    ask_before: bool | None = None


class McpDiscoverResponse(BaseModel):
    transport: str | None = None
    protocol_version: str | None = None
    tools_found: int = Field(ge=0)
    tools_added: int = Field(ge=0)
    tools_removed: int = Field(ge=0)
    tools_changed: list[str] = Field(default_factory=list, max_length=500)
    errors: list[str] = Field(default_factory=list, max_length=50)
