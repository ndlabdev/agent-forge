from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ── Sessions ──────────────────────────────────────────────────


class ChatSessionCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class ChatSessionUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def title_stripped(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Title cannot be empty")
        return v


class ChatSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    agent_id: str
    user_id: str
    title: str
    message_count: int
    total_tokens: int
    total_cost: Decimal
    last_message_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ChatSessionWithAgent(ChatSessionOut):
    agent_name: str | None = None


# ── Messages ──────────────────────────────────────────────────


class ChatResearchOptions(BaseModel):
    """Answer this turn with a Deep Research report (uses the conversation
    as context). No plan review in chat — the conversation clarifies."""

    depth: Literal["quick", "standard", "deep"] = "quick"
    include_kb: bool = True


class ChatMessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=10_000)
    attachments_run_id: str | None = Field(default=None, max_length=64)
    research: ChatResearchOptions | None = None

    @field_validator("content")
    @classmethod
    def content_stripped(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Message content cannot be empty")
        return v


class ChatMessageAttachment(BaseModel):
    id: str
    filename: str
    content_type: str
    size: int


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    session_id: str
    sequence: int
    role: str
    content: str
    run_id: str | None
    attachments: list[ChatMessageAttachment] | None
    sources: list[dict[str, Any]] | None = None
    tokens: int
    cost: Decimal
    error: str | None
    created_at: datetime
    # The answer's rating (via its run): -1 / 0 / 1, and why it was rated down.
    rating: int | None = None
    feedback: dict[str, Any] | None = None


class ChatSessionDetail(ChatSessionWithAgent):
    messages: list[ChatMessageOut]


class ChatSendResponse(BaseModel):
    user_message: ChatMessageOut
    assistant_message: ChatMessageOut
    run_id: str
