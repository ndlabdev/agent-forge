import re
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{1,48}[a-z0-9]$")
_PARAM_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")


# ── The rules on what a tool is made of (docs/CUSTOM_TOOLS_PLAN.md CT0) ──


def _check_name(v: str) -> str:
    if not _NAME_RE.match(v):
        raise ValueError("Name must start with a letter, contain only lowercase letters, digits, "
                         "and underscores, and be 3-50 characters")
    if v.startswith("mcp_"):
        raise ValueError("Names starting with mcp_ belong to MCP servers' tools")
    return v


def _check_url(v: str) -> str:
    from app.tools.custom_templates import host_problem
    problem = host_problem(v)
    if problem:
        raise ValueError(problem)
    return v


def _check_headers(v: dict[str, Any]) -> dict[str, str]:
    from app.tools import custom_templates as tpl
    if len(v) > tpl.MAX_HEADERS:
        raise ValueError(f"Up to {tpl.MAX_HEADERS} headers")
    for key, value in v.items():
        if not tpl.HEADER_NAME.match(key):
            raise ValueError(f"'{key[:100]}' isn't a valid header name")
        if key.lower() in tpl.BLOCKED_HEADERS:
            raise ValueError(f"'{key}' is set by the connection itself")
        if not isinstance(value, str):
            raise ValueError(f"The header {key}'s value must be text")
        if len(value) > tpl.MAX_HEADER_VALUE or "\r" in value or "\n" in value:
            raise ValueError(f"The header {key}'s value is too long or has a line break")
    return v


def _check_query(v: dict[str, Any]) -> dict[str, str]:
    from app.tools import custom_templates as tpl
    if len(v) > tpl.MAX_QUERY:
        raise ValueError(f"Up to {tpl.MAX_QUERY} query parameters")
    for key, value in v.items():
        if not key or len(key) > 100:
            raise ValueError("A query parameter needs a name (up to 100 characters)")
        if not isinstance(value, str) or len(value) > tpl.MAX_QUERY_VALUE:
            raise ValueError(f"The query parameter {key}'s value must be text, up to {tpl.MAX_QUERY_VALUE} characters")
    return v


def _check_body(v: Any) -> Any:
    from app.tools import custom_templates as tpl
    if v is not None and tpl.size(v) > tpl.MAX_BODY_BYTES:
        raise ValueError(f"The body template is over {tpl.MAX_BODY_BYTES // 1024} KB")
    return v


def _check_schema(v: dict[str, Any]) -> dict[str, Any]:
    from jsonschema import Draft202012Validator
    from jsonschema.exceptions import SchemaError

    from app.tools import custom_templates as tpl
    if tpl.size(v) > tpl.MAX_SCHEMA_BYTES:
        raise ValueError(f"The parameters are over {tpl.MAX_SCHEMA_BYTES // 1024} KB")
    if v.get("type") != "object":
        raise ValueError("input_schema.type must be 'object'")
    props = v.get("properties")
    if not isinstance(props, dict):
        raise ValueError("input_schema must have 'properties'")
    if len(props) > tpl.MAX_PARAMS:
        raise ValueError(f"Up to {tpl.MAX_PARAMS} parameters")
    for name in props:
        if not _PARAM_NAME.match(name):
            raise ValueError(f"'{name[:64]}' isn't a valid parameter name (letters, digits, _)")
    required = v.get("required") or []
    if not isinstance(required, list) or any(r not in props for r in required):
        raise ValueError("Every required parameter must be one of its parameters")
    try:
        Draft202012Validator.check_schema(v)
    except SchemaError as exc:
        raise ValueError(f"The parameters aren't a valid JSON Schema: {exc.message[:200]}") from exc
    return v


def _check_test_payload(v: dict[str, Any] | None) -> dict[str, Any] | None:
    from app.tools import custom_templates as tpl
    if v is not None and tpl.size(v) > tpl.MAX_TEST_PAYLOAD_BYTES:
        raise ValueError(f"The test input is over {tpl.MAX_TEST_PAYLOAD_BYTES // 1024} KB")
    return v


def _check_auth(v: dict[str, str] | None) -> dict[str, str] | None:
    if v is None:
        return v
    if len(v) > 10 or any(not isinstance(x, str) or len(x) > 4000 or len(k) > 50 for k, x in v.items()):
        raise ValueError("The authentication settings are too long")
    return v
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
    headers_template: dict[str, Any] = Field(default_factory=dict)
    body_template: dict[str, Any] | list[Any] | None = None
    query_params_template: dict[str, Any] | None = None
    auth_type: str | None = Field(default=None, max_length=20)
    auth_config: dict[str, str] | None = None
    timeout_seconds: int = Field(default=15, ge=1, le=30)
    test_payload: dict[str, Any] | None = None
    org_tool: bool = False
    # Left out: it asks unless it is a GET (Q2).
    ask_before: bool | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        return _check_name(v)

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
        return _check_url(v)

    @field_validator("auth_type")
    @classmethod
    def validate_auth_type(cls, v: str | None) -> str | None:
        if v is not None and v not in _ALLOWED_AUTH_TYPES:
            raise ValueError(f"auth_type must be one of: {', '.join(sorted(_ALLOWED_AUTH_TYPES))}")
        return v

    @field_validator("input_schema")
    @classmethod
    def validate_input_schema(cls, v: dict) -> dict:
        return _check_schema(v)

    @field_validator("headers_template")
    @classmethod
    def validate_headers_template(cls, v: dict) -> dict:
        return _check_headers(v)

    @field_validator("query_params_template")
    @classmethod
    def validate_query(cls, v: dict | None) -> dict | None:
        return None if v is None else _check_query(v)

    @field_validator("body_template")
    @classmethod
    def validate_body(cls, v: Any) -> Any:
        return _check_body(v)

    @field_validator("test_payload")
    @classmethod
    def validate_test_payload(cls, v: dict | None) -> dict | None:
        return _check_test_payload(v)

    @field_validator("auth_config")
    @classmethod
    def validate_auth_config(cls, v: dict | None) -> dict | None:
        return _check_auth(v)


class CustomToolUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, min_length=1, max_length=2000)
    input_schema: dict[str, Any] | None = None
    http_method: str | None = Field(default=None, max_length=10)
    url_template: str | None = Field(default=None, min_length=1, max_length=2000)
    headers_template: dict[str, Any] | None = None
    body_template: dict[str, Any] | list[Any] | None = None
    query_params_template: dict[str, Any] | None = None
    auth_type: str | None = Field(default=None, max_length=20)
    auth_config: dict[str, str] | None = None
    timeout_seconds: int | None = Field(default=None, ge=1, le=30)
    test_payload: dict[str, Any] | None = None
    ask_before: bool | None = None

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
        return None if v is None else _check_url(v)

    @field_validator("auth_type")
    @classmethod
    def validate_auth_type(cls, v: str | None) -> str | None:
        if v is not None and v not in _ALLOWED_AUTH_TYPES:
            raise ValueError(f"auth_type must be one of: {', '.join(sorted(_ALLOWED_AUTH_TYPES))}")
        return v

    @field_validator("input_schema")
    @classmethod
    def validate_input_schema(cls, v: dict | None) -> dict | None:
        return None if v is None else _check_schema(v)

    @field_validator("headers_template")
    @classmethod
    def validate_headers_template(cls, v: dict | None) -> dict | None:
        return None if v is None else _check_headers(v)

    @field_validator("query_params_template")
    @classmethod
    def validate_query(cls, v: dict | None) -> dict | None:
        return None if v is None else _check_query(v)

    @field_validator("body_template")
    @classmethod
    def validate_body(cls, v: Any) -> Any:
        return _check_body(v)

    @field_validator("test_payload")
    @classmethod
    def validate_test_payload(cls, v: dict | None) -> dict | None:
        return _check_test_payload(v)

    @field_validator("auth_config")
    @classmethod
    def validate_auth_config(cls, v: dict | None) -> dict | None:
        return _check_auth(v)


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
    body_template: dict[str, Any] | list[Any] | None = None
    query_params_template: dict[str, str] | None = None
    auth_type: str | None = None
    has_auth: bool = False
    timeout_seconds: int
    is_active: bool
    test_payload: dict[str, Any] | None = None
    ask_before: bool = True
    # read_only | writes | destructive — what its method says it does.
    risk: str = "read_only"
    # Live agents of its space that have it.
    used_by: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

    @field_validator("has_auth", mode="before")
    @classmethod
    def compute_has_auth(cls, v: Any, info: Any) -> bool:
        return False  # Will be set manually in the API layer


class CustomToolTestRequest(BaseModel):
    input_params: dict[str, Any] = Field(default_factory=dict)

    @field_validator("input_params")
    @classmethod
    def validate_input(cls, v: dict[str, Any]) -> dict[str, Any]:
        return _check_test_payload(v) or {}


class CustomToolTestResponse(BaseModel):
    status_code: int
    reason: str = ""
    headers: dict[str, str]
    body: str
    truncated: bool = False
    latency_ms: int
    is_error: bool = False
    # Why it couldn't be sent (arguments, a secret, the address…): nothing reached the server.
    error_message: str | None = None
    # What was sent, credentials masked: method, URL, header names.
    request: dict[str, Any] | None = None


class CustomToolDraft(CustomToolCreate):
    """A tool being written: checked as it would be saved (its name may still be empty)."""
    name: str = Field(default="draft_tool", min_length=3, max_length=50)
    display_name: str = Field(default="Draft", min_length=1, max_length=100)
    description: str = Field(default="Draft", min_length=1, max_length=2000)


class CustomToolTry(BaseModel):
    """Try a tool before saving it (docs/CUSTOM_TOOLS_PLAN.md CT2)."""
    tool: CustomToolDraft
    input_params: dict[str, Any] = Field(default_factory=dict)
    # Editing a saved tool: its saved credentials are used unless new ones are given.
    tool_id: str | None = Field(default=None, max_length=64)

    @field_validator("input_params")
    @classmethod
    def validate_input(cls, v: dict[str, Any]) -> dict[str, Any]:
        return _check_test_payload(v) or {}
