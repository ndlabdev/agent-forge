import re
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{1,48}[a-z0-9]$")
_ALLOWED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}
_ALLOWED_AUTH_TYPES = {"none", "bearer", "api_key", "basic"}

# Tier limits for custom tools
CUSTOM_TOOL_LIMITS = {"free": 20, "pro": 50, "business": 100}


class CustomToolCreate(BaseModel):
    name: str = Field(min_length=3, max_length=50)
    display_name: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1, max_length=2000)
    input_schema: dict[str, Any] = Field(default_factory=lambda: {"type": "object", "properties": {}, "required": []})
    http_method: str = Field(default="GET", max_length=10)
    url_template: str = Field(min_length=1, max_length=2000)
    headers_template: dict[str, str] = Field(default_factory=dict)
    body_template: dict[str, Any] | None = None
    query_params_template: dict[str, str] | None = None
    auth_type: str | None = Field(default=None, max_length=20)
    auth_config: dict[str, str] | None = None
    timeout_seconds: int = Field(default=15, ge=1, le=30)
    test_payload: dict[str, Any] | None = None
    org_tool: bool = False

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        if not _NAME_RE.match(v):
            raise ValueError(
                "Name must start with a letter, contain only lowercase letters, digits, "
                "and underscores, and be 3-50 characters"
            )
        return v

    @field_validator("http_method")
    @classmethod
    def validate_method(cls, v: str) -> str:
        v = v.upper()
        if v not in _ALLOWED_METHODS:
            raise ValueError(f"HTTP method must be one of: {', '.join(sorted(_ALLOWED_METHODS))}")
        return v

    @field_validator("url_template")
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

    @field_validator("input_schema")
    @classmethod
    def validate_input_schema(cls, v: dict) -> dict:
        if v.get("type") != "object":
            raise ValueError("input_schema.type must be 'object'")
        if "properties" not in v:
            raise ValueError("input_schema must have 'properties'")
        return v

    @field_validator("headers_template")
    @classmethod
    def validate_headers_template(cls, v: dict[str, str]) -> dict[str, str]:
        if len(v) > 50:
            raise ValueError("Maximum 50 headers allowed")
        return v


class CustomToolUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, min_length=1, max_length=2000)
    input_schema: dict[str, Any] | None = None
    http_method: str | None = Field(default=None, max_length=10)
    url_template: str | None = Field(default=None, min_length=1, max_length=2000)
    headers_template: dict[str, str] | None = None
    body_template: dict[str, Any] | None = None
    query_params_template: dict[str, str] | None = None
    auth_type: str | None = Field(default=None, max_length=20)
    auth_config: dict[str, str] | None = None
    timeout_seconds: int | None = Field(default=None, ge=1, le=30)
    test_payload: dict[str, Any] | None = None

    @field_validator("http_method")
    @classmethod
    def validate_method(cls, v: str | None) -> str | None:
        if v is not None:
            v = v.upper()
            if v not in _ALLOWED_METHODS:
                raise ValueError(f"HTTP method must be one of: {', '.join(sorted(_ALLOWED_METHODS))}")
        return v

    @field_validator("url_template")
    @classmethod
    def validate_url(cls, v: str | None) -> str | None:
        if v is not None and not v.startswith(("http://", "https://")):
            raise ValueError("URL must start with http:// or https://")
        return v

    @field_validator("auth_type")
    @classmethod
    def validate_auth_type(cls, v: str | None) -> str | None:
        if v is not None and v not in _ALLOWED_AUTH_TYPES:
            raise ValueError(f"auth_type must be one of: {', '.join(sorted(_ALLOWED_AUTH_TYPES))}")
        return v

    @field_validator("input_schema")
    @classmethod
    def validate_input_schema(cls, v: dict | None) -> dict | None:
        if v is not None:
            if v.get("type") != "object":
                raise ValueError("input_schema.type must be 'object'")
            if "properties" not in v:
                raise ValueError("input_schema must have 'properties'")
        return v


class CustomToolOut(BaseModel):
    id: str
    user_id: str
    org_id: str | None = None
    name: str
    display_name: str
    description: str
    input_schema: dict[str, Any]
    http_method: str
    url_template: str
    headers_template: dict[str, str]
    body_template: dict[str, Any] | None = None
    query_params_template: dict[str, str] | None = None
    auth_type: str | None = None
    has_auth: bool = False
    timeout_seconds: int
    is_active: bool
    test_payload: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

    @field_validator("has_auth", mode="before")
    @classmethod
    def compute_has_auth(cls, v: Any, info: Any) -> bool:
        return False  # Will be set manually in the API layer


class CustomToolTestRequest(BaseModel):
    input_params: dict[str, Any] = Field(default_factory=dict)


class CustomToolTestResponse(BaseModel):
    status_code: int
    headers: dict[str, str]
    body: str
    latency_ms: int
    is_error: bool = False
    error_message: str | None = None
