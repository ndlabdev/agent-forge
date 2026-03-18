from datetime import datetime

from pydantic import BaseModel, Field, HttpUrl, field_validator

from app.models.run import RunStatus

VALID_EVENTS = RunStatus.TERMINAL


class WebhookUpdate(BaseModel):
    callback_url: HttpUrl | None = None
    callback_secret: str | None = Field(default=None, min_length=16, max_length=256)
    events: list[str] | None = None
    is_active: bool | None = None

    @field_validator("callback_url")
    @classmethod
    def callback_url_must_be_https(cls, v: HttpUrl | None) -> HttpUrl | None:
        if v is not None and str(v).startswith("http://"):
            raise ValueError("Callback URL must use HTTPS")
        return v

    @field_validator("events")
    @classmethod
    def validate_events(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        if len(v) > 20:
            raise ValueError("Maximum 20 events allowed")
        invalid = set(v) - VALID_EVENTS
        if invalid:
            raise ValueError(f"Invalid events: {invalid}. Must be: {VALID_EVENTS}")
        return v


class WebhookOut(BaseModel):
    id: str
    agent_id: str
    trigger_token: str
    trigger_url: str
    callback_url: str | None
    callback_secret_hint: str | None
    events: list[str]
    is_active: bool
    last_triggered_at: datetime | None
    last_callback_at: datetime | None
    total_triggers: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class WebhookTestRequest(BaseModel):
    callback_url: HttpUrl | None = None

    @field_validator("callback_url")
    @classmethod
    def callback_url_must_be_https(cls, v: HttpUrl | None) -> HttpUrl | None:
        if v is not None and str(v).startswith("http://"):
            raise ValueError("Callback URL must use HTTPS")
        return v


class WebhookTriggerRequest(BaseModel):
    task: str = Field(min_length=1, max_length=10000)
