from datetime import datetime

from pydantic import BaseModel, Field, field_validator

VALID_SCOPES = {"agents:read", "agents:write", "runs:read", "runs:create"}


class PlatformKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    scopes: list[str] = Field(..., min_length=1, max_length=10)
    expires_in_days: int | None = Field(None, ge=1, le=365)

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
    is_active: bool
    last_used_at: datetime | None
    expires_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class PlatformKeyCreated(PlatformKeyOut):
    """Returned only on creation — includes the plaintext key (shown once)."""
    plain_key: str
