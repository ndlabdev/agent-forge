from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator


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
    # Shown in the chat's header: https only (an http image would be mixed content).
    logo_url: str | None = Field(None, max_length=2048, pattern=r"^https://[^\s\"'<>]+$")
    # Questions a visitor can tap to start with (shown until the first message).
    starters: list[Annotated[str, Field(min_length=1, max_length=120)]] = Field(default_factory=list, max_length=4)
    # The language of what the widget itself says (buttons, notices, refusals).
    language: Literal["en", "vi"] = "en"
    # Show visitors the titles of the knowledge an answer used (never its text).
    show_sources: bool = False

    @field_validator("logo_url", mode="before")
    @classmethod
    def _blank_logo(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v


class WidgetChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=10000)


class WidgetRateRequest(BaseModel):
    run_id: str = Field(..., min_length=1, max_length=64)
    # 1 thumbs up, -1 thumbs down, 0 takes it back.
    rating: Literal[-1, 0, 1]


ToolName = Annotated[str, Field(min_length=1, max_length=100)]


class WidgetCreate(BaseModel):
    allowed_domains: list[DomainStr] = Field(default_factory=list, max_length=20)
    config: WidgetConfig = Field(default_factory=WidgetConfig)
    # Action tools of the agent visitors may make it use (read-only ones always).
    visitor_tools: list[ToolName] = Field(default_factory=list, max_length=20)
    # Messages a day across all visitors.
    daily_limit: int = Field(500, ge=1, le=100_000)


class WidgetUpdate(BaseModel):
    allowed_domains: list[DomainStr] | None = Field(None, max_length=20)
    config: WidgetConfig | None = None
    is_active: bool | None = None
    visitor_tools: list[ToolName] | None = Field(None, max_length=20)
    daily_limit: int | None = Field(None, ge=1, le=100_000)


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
    visitor_tools: list[str] = Field(default_factory=list)
    daily_limit: int = 500
    # Filled by the API: messages today, and the agent's tools visitors can't
    # use unless allowed (to choose from).
    messages_today: int = 0
    action_tools: list[str] = Field(default_factory=list)
    # Visitors' conversations, and visitors seen in the last 90 days (older ones are pruned).
    conversations: int = 0
    visitors: int = 0

    model_config = {"from_attributes": True}


class WidgetPublicConfig(BaseModel):
    """Public config returned to the widget embed (no sensitive data)."""
    agent_name: str
    config: dict
    # Where "Powered by AgentForge" leads.
    site_url: str = ""
