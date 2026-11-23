from datetime import datetime
from typing import Any

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ResearchSubQuestionIn(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    queries: list[str] = Field(default_factory=list, max_length=5)


class ResearchPlanIn(BaseModel):
    """A research plan as returned by POST /agents/{id}/research/plan, possibly
    edited by the user. Per-depth limits are enforced on top of these caps."""

    title: str = Field(default="", max_length=200)
    language: str = Field(default="en", max_length=10)
    objective: str = Field(min_length=1, max_length=1000)
    subquestions: list[ResearchSubQuestionIn] = Field(min_length=1, max_length=10)


class ClarificationAnswer(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    answer: str = Field(default="", max_length=500)


class ResearchOptions(BaseModel):
    """Deep Research settings (mode = "research")."""

    depth: Literal["quick", "standard", "deep"] = "quick"
    # Also search the agent's knowledge bases (web is always searched).
    include_kb: bool = True
    # A reviewed plan — the run researches it as is, without planning again.
    plan: ResearchPlanIn | None = None
    # The user's answers to the planner's clarifying questions.
    answers: list[ClarificationAnswer] = Field(default_factory=list, max_length=3)


class ResearchPlanRequest(BaseModel):
    task: str = Field(min_length=1, max_length=10000)
    depth: Literal["quick", "standard", "deep"] = "quick"
    answers: list[ClarificationAnswer] = Field(default_factory=list, max_length=3)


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


class RunOut(BaseModel):
    id: str
    agent_id: str
    # Whose run, by name, when it isn't yours (one who manages its agent sees everyone's).
    run_by: str | None = None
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
    origin: str | None = None
    research: dict[str, Any] | None = None
    attachments: list[RunAttachment] | None = None
    sources: list[dict[str, Any]] | None = None
    retrieval_usage: dict[str, Any] | None = None
    # Structured output: the parsed answer (agents with an output schema).
    output: dict[str, Any] | None = None
    guardrail_events: list[dict[str, Any]] | None = None
    # Tools its agent has that this run couldn't use (it went on without them).
    missing_tools: list[str] | None = None
    rating: int | None = None
    feedback: dict[str, Any] | None = None
    schedule_id: str | None = None
    batch_id: str | None = None
    # Where it came from (api/v1/runs.RUN_SOURCES); a chat turn's conversation.
    source: str | None = None
    session_id: str | None = None
    # Run detail only: how long it waited for a person to approve its tools (part of duration_ms).
    waited_ms: int | None = None
    # A run made by another run (a step, a delegation): that run.
    parent_run_id: str | None = None
    # A run made by a step of a multi-step agent's run: that step's number.
    pipeline_step: int | None = None
    # Run detail of a multi-step agent's run only: its steps (with agent
    # names), where it is, the total its steps cost — and the runs they made.
    pipeline_view: dict[str, Any] | None = None
    child_runs: list[dict[str, Any]] | None = None
    # Run detail only: the run is part of a tree of runs (it has a parent or children).
    is_tree_node: bool | None = None
    # The Prompt Library prompt (and version) its instructions came from; the
    # prompt's name only on the run's page, for someone who sees the prompt.
    prompt_template_id: str | None = None
    prompt_version: int | None = None
    prompt_name: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class RunListOut(BaseModel):
    """Lightweight schema for list endpoints — excludes heavy columns."""

    id: str
    agent_id: str
    # Whose run, by name, when it isn't yours (one who manages its agent sees everyone's).
    run_by: str | None = None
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
    origin: str | None = None
    rating: int | None = None
    schedule_id: str | None = None
    batch_id: str | None = None
    parent_run_id: str | None = None
    # Where it came from (api/v1/runs.RUN_SOURCES); a chat turn's conversation.
    source: str | None = None
    session_id: str | None = None
    # Sub-agent runs it made (delegation; its tree is on the run's page).
    sub_agent_runs: int = 0
    created_at: datetime

    model_config = {"from_attributes": True}


class RunFeedback(BaseModel):
    """Why an answer was rated down — Auto-Optimize uses it to judge whether
    a revised prompt fixed the problem."""
    reason: Literal["wrong", "incomplete", "ignored_instructions", "format", "too_long", "other"]
    comment: str | None = Field(default=None, max_length=500)


class RunRatingUpdate(BaseModel):
    rating: int | None = Field(default=None, ge=-1, le=1, description="Rating: -1 (bad), 0 (neutral), 1 (good), null (clear)")
    # Only kept with a thumbs-down; any other rating clears it.
    feedback: RunFeedback | None = None
