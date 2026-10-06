import re
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

MAX_HEADERS = 10
_HEADER_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,63}$")
# Set by the sender itself (or meaningless / dangerous to override).
_RESERVED = {"host", "content-type", "content-length", "transfer-encoding", "connection", "upgrade", "te",
             "proxy-authorization", "cookie"}


def _check_endpoint(v: str) -> str:
    from app.config import get_settings
    from app.core.tracing import check_endpoint
    return check_endpoint(v, allow_http=get_settings().DEBUG)


def _check_headers(v: dict[str, str] | None) -> dict[str, str] | None:
    if v is None:
        return None
    if len(v) > MAX_HEADERS:
        raise ValueError(f"At most {MAX_HEADERS} headers")
    for name, value in v.items():
        if not _HEADER_NAME.match(name):
            raise ValueError(f"Invalid header name: {name[:64]!r}")
        if name.lower() in _RESERVED:
            raise ValueError(f"The {name} header is set automatically")
        if not isinstance(value, str) or len(value) > 4000 or any(c in value for c in "\r\n\0"):
            raise ValueError(f"Invalid value for header {name}")
    return v


class TraceExportCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    endpoint: str = Field(min_length=8, max_length=500)
    headers: dict[str, str] | None = None
    include_content: bool = False
    enabled: bool = True

    _endpoint = field_validator("endpoint")(classmethod(lambda cls, v: _check_endpoint(v)))
    _headers = field_validator("headers")(classmethod(lambda cls, v: _check_headers(v)))


class TraceExportUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    endpoint: str | None = Field(default=None, min_length=8, max_length=500)
    # Replaces all headers when given (values are write-only); omit to keep them.
    headers: dict[str, str] | None = None
    include_content: bool | None = None
    enabled: bool | None = None

    _endpoint = field_validator("endpoint")(classmethod(lambda cls, v: v if v is None else _check_endpoint(v)))
    _headers = field_validator("headers")(classmethod(lambda cls, v: _check_headers(v)))


class TraceExportOut(BaseModel):
    id: str
    name: str
    endpoint: str
    header_names: list[str]
    include_content: bool
    enabled: bool
    last_status: str | None = None
    last_error: str | None = None
    last_export_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
