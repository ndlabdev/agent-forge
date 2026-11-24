from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, Field, field_validator, model_validator


TaskStr = Annotated[str, Field(min_length=1, max_length=10000)]


class BatchRunCreate(BaseModel):
    """Either a list of tasks, or a table: a template and the rows it is filled
    in from (core/batch_table.py checks and fills it)."""
    tasks: list[TaskStr] | None = Field(default=None, min_length=1, max_length=2000)
    template: str | None = Field(default=None, min_length=1, max_length=10000)
    columns: list[Annotated[str, Field(min_length=1, max_length=64)]] | None = Field(default=None, min_length=1, max_length=30)
    rows: list[list[Annotated[str, Field(max_length=5000)] | None]] | None = Field(default=None, min_length=1, max_length=2000)
    # How many of its tasks run at once; the plan sets the ceiling (workers/batch_runner.py).
    concurrency: int = Field(3, ge=1, le=10)

    @field_validator("tasks")
    @classmethod
    def validate_tasks(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        cleaned = [t.strip() for t in v if t.strip()]
        if not cleaned:
            raise ValueError("At least one non-blank task is required")
        return cleaned

    @model_validator(mode="after")
    def one_way_in(self):
        table = (self.template, self.columns, self.rows)
        if self.tasks is not None:
            if any(part is not None for part in table):
                raise ValueError("Send either tasks, or template + columns + rows")
        elif any(part is None for part in table):
            raise ValueError("Send either tasks, or template + columns + rows")
        return self

    @property
    def task_count(self) -> int:
        return len(self.tasks) if self.tasks is not None else len(self.rows or [])


class BatchEstimateRequest(BaseModel):
    """How many tasks the batch would have (the tasks themselves aren't needed to price it)."""
    count: int | None = Field(default=None, ge=1, le=2000)
    tasks: list[TaskStr] | None = Field(default=None, min_length=1, max_length=2000)

    @model_validator(mode="after")
    def some_count(self):
        if self.count is None and not self.tasks:
            raise ValueError("count is required")
        return self

    @property
    def task_count(self) -> int:
        return self.count if self.count is not None else len(self.tasks or [])


class BatchRunOut(BaseModel):
    id: str
    agent_id: str
    status: str
    total_count: int
    completed_count: int
    failed_count: int
    cancelled_count: int
    # Rows that finished with nothing in their answer ("Nothing found").
    empty_count: int = 0
    # Rows left out: empty in the columns the template uses (never run).
    skipped_count: int = 0
    # Credits taken for its rows so far (an agent with steps: see its runs).
    charged_credits: int = 0
    concurrency: int
    stop_reason: str | None = None
    # Table mode: the template its tasks were made from, and the table's columns.
    task_template: str | None = None
    columns: list[str] | None = None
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
    attempt: int = 0
    # Table mode: the row the task was made from.
    data: dict[str, str] | None = None
    error: str | None
    # It finished, but its answer is empty: "Nothing found".
    empty: bool = False
    result: str | None = None
    # An agent with an output schema: its answer's top-level fields (values cut short).
    output: dict[str, Any] | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class BatchRunDetailOut(BatchRunOut):
    items: list[BatchRunItemOut] = []


class BatchRunEstimate(BaseModel):
    total_tasks: int
    credit_cost_per_task: int
    # A row's expected credits, a fraction: the list is charged the next whole credit of their sum.
    credits_per_row: float
    # What each row costs on top of its model use (None: not priced by use — an
    # agent with steps, or your own key), and the model use one credit covers.
    row_credits: float | None = None
    credit_value_usd: float = 0.01
    total_credits: int
    model: str
    has_byok: bool
