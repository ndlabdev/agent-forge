from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field


DomainStr = Annotated[str, Field(
    min_length=1, max_length=253,
    pattern=r"^[a-zA-Z0-9]([a-zA-Z0-9\-]*[a-zA-Z0-9])?(\.[a-zA-Z0-9]([a-zA-Z0-9\-]*[a-zA-Z0-9])?)*$",
)]


class WidgetConfig(BaseModel):
    primary_color: str = Field("#6366f1", pattern=r"^#[0-9a-fA-F]{3,8}$", max_length=20)
    position: Literal["bottom-right", "bottom-left"] = "bottom-right"
    welcome_message: str = Field("Hi! How can I help you?", max_length=500)
    placeholder_text: str = Field("Type a message...", max_length=200)
    title: str = Field("Chat", max_length=100)
    logo_url: str | None = Field(None, max_length=2048)


class WidgetChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=10000)


class WidgetCreate(BaseModel):
    allowed_domains: list[DomainStr] = Field(default_factory=list, max_length=20)
    config: WidgetConfig = Field(default_factory=WidgetConfig)


class WidgetUpdate(BaseModel):
    allowed_domains: list[DomainStr] | None = Field(None, max_length=20)
    config: WidgetConfig | None = None
    is_active: bool | None = None


class WidgetOut(BaseModel):
    id: str
    agent_id: str
    widget_key: str
    is_active: bool
    allowed_domains: list[str]
    config: dict
    total_conversations: int
    last_conversation_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class WidgetPublicConfig(BaseModel):
    """Public config returned to the widget embed (no sensitive data)."""
    agent_name: str
    config: dict
