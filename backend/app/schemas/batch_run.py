from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, field_validator


TaskStr = Annotated[str, Field(min_length=1, max_length=10000)]


class BatchRunCreate(BaseModel):
    tasks: list[TaskStr] = Field(..., min_length=1, max_length=500)
    # How many of its tasks run at once; the plan sets the ceiling (workers/batch_runner.py).
    concurrency: int = Field(3, ge=1, le=10)

    @field_validator("tasks")
    @classmethod
    def validate_tasks(cls, v: list[str]) -> list[str]:
        cleaned = [t.strip() for t in v if t.strip()]
        if not cleaned:
            raise ValueError("At least one non-blank task is required")
        return cleaned


class BatchRunOut(BaseModel):
    id: str
    agent_id: str
    status: str
    total_count: int
    completed_count: int
    failed_count: int
    cancelled_count: int
    concurrency: int
    stop_reason: str | None = None
    created_at: datetime
    completed_at: datetime | None

    model_config = {"from_attributes": True}


class BatchRunItemOut(BaseModel):
    id: str
    batch_id: str
    run_id: str | None
    position: int
    task: str
    status: str
    error: str | None
    result: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class BatchRunDetailOut(BatchRunOut):
    items: list[BatchRunItemOut] = []


class BatchRunEstimate(BaseModel):
    total_tasks: int
    credit_cost_per_task: int
    total_credits: int
    model: str
    has_byok: bool
