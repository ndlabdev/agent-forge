from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

_ALLOWED_TRANSPORTS = {"sse", "streamable_http"}
_ALLOWED_AUTH_TYPES = {"none", "bearer", "api_key", "basic"}

MCP_SERVER_LIMITS = {"free": 3, "pro": 10, "business": 25}

_MAX_HEADER_KEY_LEN = 100
_MAX_HEADER_VALUE_LEN = 4000
_MAX_AUTH_CONFIG_KEY_LEN = 50
_MAX_AUTH_CONFIG_VALUE_LEN = 4000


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


class McpServerCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    url: str = Field(min_length=1, max_length=2000)
    transport: str = Field(default="sse", min_length=1, max_length=20)
    auth_type: str | None = Field(default=None, max_length=20)
    auth_config: dict[str, str] | None = None
    headers: dict[str, str] = Field(default_factory=dict)
    org_server: bool = False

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
        return _validate_str_dict(v, 20, _MAX_HEADER_KEY_LEN, _MAX_HEADER_VALUE_LEN, "headers")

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
        if v is None:
            return v
        return _validate_str_dict(v, 20, _MAX_HEADER_KEY_LEN, _MAX_HEADER_VALUE_LEN, "headers")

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
    transport: str
    auth_type: str | None = None
    has_auth: bool = False
    is_active: bool
    last_discovered_at: datetime | None = None
    last_error: str | None = None
    tool_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class McpServerDetailOut(McpServerOut):
    headers: dict[str, str] = Field(default_factory=dict)


class McpServerToolOut(BaseModel):
    id: str
    server_id: str
    name: str
    description: str | None = None
    input_schema: dict[str, Any]
    is_enabled: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class McpToolToggle(BaseModel):
    is_enabled: bool


class McpDiscoverResponse(BaseModel):
    tools_found: int = Field(ge=0)
    tools_added: int = Field(ge=0)
    tools_removed: int = Field(ge=0)
    errors: list[str] = Field(default_factory=list, max_length=50)
