from datetime import datetime

from pydantic import BaseModel, Field, field_validator


# ── Variant schemas ────────────────────────────────────────

class VariantInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    system_prompt: str | None = Field(default=None, max_length=50000)
    model: str | None = Field(default=None, max_length=100)

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Variant name cannot be empty or whitespace only")
        return v.strip()


class VariantOut(BaseModel):
    id: str
    test_id: str
    name: str
    system_prompt: str | None
    model: str | None
    variant_order: int
    avg_cost: float | None
    avg_tokens: float | None
    avg_duration_ms: float | None
    avg_output_length: float | None
    success_rate: float | None
    total_runs: int
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Test schemas ───────────────────────────────────────────

class ABTestCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    variants: list[VariantInput] = Field(min_length=2, max_length=5)
    tasks: list[str] = Field(min_length=1, max_length=20)

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Name cannot be empty or whitespace only")
        return v.strip()

    @field_validator("tasks")
    @classmethod
    def tasks_validated(cls, v: list[str]) -> list[str]:
        cleaned: list[str] = []
        for task in v:
            if not task or not task.strip():
                raise ValueError("Each task must be a non-empty string")
            if len(task) > 10000:
                raise ValueError("Each task must be at most 10000 characters")
            cleaned.append(task.strip())
        if not cleaned:
            raise ValueError("At least one task is required")
        return cleaned

    @field_validator("variants")
    @classmethod
    def variants_unique_names(cls, v: list[VariantInput]) -> list[VariantInput]:
        names = [var.name.lower() for var in v]
        if len(names) != len(set(names)):
            raise ValueError("Variant names must be unique")
        return v


class ABTestOut(BaseModel):
    id: str
    agent_id: str
    name: str
    description: str | None
    status: str
    variant_count: int
    task_count: int
    completed_runs: int
    total_runs: int
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class TaskAttachmentOut(BaseModel):
    id: str
    filename: str
    content_type: str
    size: int

    model_config = {"from_attributes": True}


class ABTestDetailOut(ABTestOut):
    variants: list[VariantOut] = []
    tasks: list[str] = []
    task_attachments: dict[str, list[TaskAttachmentOut]] | None = None


class ABTestRunOut(BaseModel):
    id: str
    test_id: str
    variant_id: str
    run_id: str | None
    task_index: int
    task_text: str
    status: str | None
    total_cost: float | None
    total_tokens: int | None
    duration_ms: int | None
    output_length: int | None
    created_at: datetime

    model_config = {"from_attributes": True}
