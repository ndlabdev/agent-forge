from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


# ── Dataset schemas ───────────────────────────────────────────

class DatasetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Name cannot be empty or whitespace only")
        return v.strip()


class DatasetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    status: Literal["draft", "ready", "archived"] | None = None

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, v: str | None) -> str | None:
        if v is not None:
            if not v.strip():
                raise ValueError("Name cannot be empty or whitespace only")
            return v.strip()
        return v


class DatasetOut(BaseModel):
    id: str
    agent_id: str
    name: str
    description: str | None
    run_count: int
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DatasetRunAdd(BaseModel):
    run_ids: list[str] = Field(min_length=1, max_length=100)

    @field_validator("run_ids")
    @classmethod
    def run_ids_validated(cls, v: list[str]) -> list[str]:
        seen: set[str] = set()
        cleaned: list[str] = []
        for rid in v:
            if not rid or not rid.strip() or len(rid) > 50:
                raise ValueError("Each run_id must be a non-empty string of at most 50 characters")
            stripped = rid.strip()
            if stripped not in seen:
                seen.add(stripped)
                cleaned.append(stripped)
        if not cleaned:
            raise ValueError("run_ids must contain at least one valid ID")
        return cleaned


class DatasetRunOut(BaseModel):
    id: str
    dataset_id: str
    run_id: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Fine-tune job schemas ────────────────────────────────────

class FineTuneJobCreate(BaseModel):
    dataset_id: str = Field(min_length=1, max_length=50)
    # The models OpenAI currently accepts for supervised fine-tuning
    # (gpt-4o / gpt-3.5 snapshots no longer are).
    base_model: Literal[
        "gpt-4.1-mini-2025-04-14", "gpt-4.1-2025-04-14", "gpt-4.1-nano-2025-04-14",
    ] = "gpt-4.1-mini-2025-04-14"
    epochs: int = Field(default=3, ge=1, le=10)

    @field_validator("dataset_id")
    @classmethod
    def dataset_id_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("dataset_id cannot be empty or whitespace only")
        return v.strip()


class FineTuneJobOut(BaseModel):
    id: str
    agent_id: str
    dataset_id: str | None
    openai_job_id: str | None
    openai_model_id: str | None
    base_model: str
    status: str
    training_file_id: str | None
    trained_tokens: int | None
    epochs: int
    run_count: int
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
