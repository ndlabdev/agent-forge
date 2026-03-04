from datetime import datetime

from pydantic import BaseModel, Field


class ApiKeyCreate(BaseModel):
    provider: str = Field(..., pattern="^(anthropic|openai|google)$")
    api_key: str = Field(..., min_length=10, max_length=500)


class ApiKeyOut(BaseModel):
    id: str
    provider: str
    key_hint: str | None
    is_active: bool
    last_used_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}
