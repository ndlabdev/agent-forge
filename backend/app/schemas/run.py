from datetime import datetime
from typing import Any

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ResearchOptions(BaseModel):
    """Deep Research settings (mode = "research")."""

    depth: Literal["quick", "standard", "deep"] = "quick"
    # Also search the agent's knowledge bases (web is always searched).
    include_kb: bool = True


class RunCreate(BaseModel):
    task: str = Field(min_length=1, max_length=10000)
    debug: bool = False
    mode: Literal["standard", "research"] = "standard"
    research: ResearchOptions | None = None

    @field_validator("task")
    @classmethod
    def task_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Task cannot be empty or whitespace only")
        return v.strip()


class RunAttachment(BaseModel):
    id: str
    filename: str
    content_type: str
    size: int
    source: str = "upload"


class SandboxRunCreate(BaseModel):
    task: str = Field(min_length=1, max_length=5000)
    system_prompt_override: str | None = Field(default=None, max_length=50000)
    tools_override: list[str] | None = Field(default=None, max_length=10)

    @field_validator("task")
    @classmethod
    def task_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Task cannot be empty or whitespace only")
        return v.strip()

    @field_validator("tools_override")
    @classmethod
    def tools_validated(cls, v: list[str] | None) -> list[str] | None:
        if v is not None and any(len(t) > 100 or not t.strip() for t in v):
            raise ValueError("Each tool name must be 1-100 non-blank characters")
        return v


class SandboxRunOut(BaseModel):
    sandbox_run_id: str
    status: str
    result: str | None = None
    error_message: str | None = None
    steps: list[Any] = []
    total_tokens: int = 0
    total_cost: float = 0.0
    model_used: str | None = None
    duration_ms: int | None = None


class RunOut(BaseModel):
    id: str
    agent_id: str
    agent_name: str | None = None
    task: str
    status: str
    result: str | None
    error_message: str | None
    steps: list[Any]
    total_tokens: int
    total_cost: float
    credits_used: int
    model_used: str | None
    duration_ms: int | None
    timeout_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    debug_mode: bool = False
    mode: str = "standard"
    research: dict[str, Any] | None = None
    attachments: list[RunAttachment] | None = None
    sources: list[dict[str, Any]] | None = None
    retrieval_usage: dict[str, Any] | None = None
    rating: int | None = None
    schedule_id: str | None = None
    workflow_run_id: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class RunListOut(BaseModel):
    """Lightweight schema for list endpoints — excludes heavy columns."""

    id: str
    agent_id: str
    agent_name: str | None = None
    task: str
    status: str
    error_message: str | None
    total_tokens: int
    total_cost: float
    credits_used: int
    model_used: str | None
    duration_ms: int | None
    timeout_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    mode: str = "standard"
    rating: int | None = None
    schedule_id: str | None = None
    workflow_run_id: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class RunRatingUpdate(BaseModel):
    rating: int | None = Field(default=None, ge=-1, le=1, description="Rating: -1 (bad), 0 (neutral), 1 (good), null (clear)")
