from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, field_validator

ScopeStr = Annotated[str, Field(min_length=1, max_length=50)]
EventStr = Annotated[str, Field(min_length=1, max_length=50)]

VALID_SCOPES = {
    "agents:read", "agents:write",
    "runs:read", "runs:create",
    "kb:read", "kb:write",
    "schedules:read", "schedules:write",
    "chat:create", "chat:read", "chat:update", "chat:delete",
    # Eval suites and their runs — e.g. a CI job that runs a suite after a deploy.
    "evals:read", "evals:run",
}


class PlatformKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    # Up to every valid scope: the key dialog selects them all by default.
    scopes: list[ScopeStr] = Field(..., min_length=1, max_length=len(VALID_SCOPES))
    expires_in_days: int | None = Field(None, ge=1, le=365)
    # MCP / A2A: limit the key to these agents (None = every agent opened to MCP / A2A).
    agent_ids: list[Annotated[str, Field(min_length=1, max_length=64)]] | None = Field(None, max_length=50)

    @field_validator("scopes")
    @classmethod
    def validate_scopes(cls, v: list[str]) -> list[str]:
        invalid = set(v) - VALID_SCOPES
        if invalid:
            raise ValueError(f"Invalid scopes: {', '.join(sorted(invalid))}")
        return sorted(set(v))


class PlatformKeyOut(BaseModel):
    id: str
    name: str
    key_prefix: str
    scopes: list[str]
    agent_ids: list[str] | None = None
    is_active: bool
    request_count: int = 0
    error_count: int = 0
    last_used_at: datetime | None
    expires_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class PlatformKeyCreated(PlatformKeyOut):
    """Returned only on creation — includes the plaintext key (shown once)."""
    plain_key: str


VALID_WEBHOOK_EVENTS = {"run.completed", "run.failed"}


class PlatformKeyWebhookCreate(BaseModel):
    url: str = Field(..., min_length=1, max_length=500)
    events: list[EventStr] = Field(..., min_length=1, max_length=10)

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        if not v.startswith("https://"):
            raise ValueError("Webhook URL must use HTTPS")
        return v

    @field_validator("events")
    @classmethod
    def validate_events(cls, v: list[str]) -> list[str]:
        invalid = set(v) - VALID_WEBHOOK_EVENTS
        if invalid:
            raise ValueError(f"Invalid events: {', '.join(sorted(invalid))}")
        return sorted(set(v))


class PlatformKeyWebhookOut(BaseModel):
    id: str
    api_key_id: str
    url: str
    events: list[str]
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class PlatformKeyWebhookCreated(PlatformKeyWebhookOut):
    """Returned only on creation — includes the webhook secret (shown once)."""
    secret: str


class PlatformKeyStatsOut(BaseModel):
    key_id: str
    name: str
    request_count: int
    error_count: int
    last_used_at: datetime | None
    created_at: datetime
