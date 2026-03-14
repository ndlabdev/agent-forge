from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator


class RunCreate(BaseModel):
    task: str = Field(min_length=1, max_length=10000)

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
    attachments: list[RunAttachment] | None = None
    schedule_id: str | None = None
    workflow_run_id: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
