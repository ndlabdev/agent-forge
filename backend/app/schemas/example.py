from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ExampleCreate(BaseModel):
    run_id: str = Field(min_length=1, max_length=64)


class ExampleUpdate(BaseModel):
    is_active: bool


class ExampleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    agent_id: str
    run_id: str | None
    task: str
    approach: str | None
    answer: str
    source: str
    is_active: bool
    # False while the example has no vector yet (embedding provider was down);
    # it is not recalled until reindexed.
    is_indexed: bool = False
    created_at: datetime


class ExampleSuggestion(BaseModel):
    run_id: str
    task: str
    result_preview: str
    completed_at: datetime | None
