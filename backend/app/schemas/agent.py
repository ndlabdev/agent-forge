from datetime import datetime
from typing import Literal

from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.approval import ApprovalConfigUpdate
from app.schemas.collaboration import CollaborationConfigUpdate
from app.schemas.guardrails import GuardrailsConfig
from app.schemas.pipeline import MAX_STEPS, PipelineStepDef, validate_steps

# What a multi-step agent stores as its prompt: its steps' agents have the real ones.
PIPELINE_PROMPT = "(This agent runs its steps.)"


class AgentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    # Required unless the agent has steps.
    system_prompt: str = Field(default="", max_length=50000)
    # A multi-step agent: its steps, each naming one of the owner's single-step agents.
    pipeline: list[PipelineStepDef] | None = Field(default=None, min_length=1, max_length=MAX_STEPS)

    @model_validator(mode="after")
    def prompt_or_steps(self):
        if self.pipeline:
            validate_steps(self.pipeline)
            self.system_prompt = self.system_prompt or PIPELINE_PROMPT
        elif not self.system_prompt.strip():
            raise ValueError("system_prompt is required")
        return self

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Name cannot be empty or whitespace only")
        return v.strip()

    model_preference: str = Field(default="auto", max_length=100)
    tools: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("tools")
    @classmethod
    def validate_tool_names(cls, v: list[str]) -> list[str]:
        for name in v:
            if not name or len(name) > 50:
                raise ValueError("Each tool name must be 1-50 characters")
        return v
    max_steps: int = Field(default=10, ge=1, le=50)
    max_budget: float = Field(default=0.50, ge=0.01, le=10.0)
    is_public: bool = False
    org_agent: bool = False
    output_schema: dict[str, Any] | None = None
    guardrails: GuardrailsConfig | None = None

    @field_validator("output_schema")
    @classmethod
    def valid_output_schema(cls, v: dict | None) -> dict | None:
        return _check_output_schema(v)


def _check_output_schema(v: dict | None) -> dict | None:
    from app.core.structured import SchemaError, check_schema
    if v is None:
        return None
    try:
        return check_schema(v)
    except SchemaError as exc:
        raise ValueError(str(exc)) from exc


class AgentUpdate(BaseModel):
    # Replaces the agent's steps. (An agent keeps the kind it was created as.)
    pipeline: list[PipelineStepDef] | None = Field(default=None, min_length=1, max_length=MAX_STEPS)

    @model_validator(mode="after")
    def steps_refer_to_steps(self):
        if self.pipeline:
            validate_steps(self.pipeline)
        return self

    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    system_prompt: str | None = Field(default=None, min_length=1, max_length=50000)
    model_preference: str | None = Field(default=None, max_length=100)
    tools: list[str] | None = Field(default=None, max_length=20)
    max_steps: int | None = Field(default=None, ge=1, le=50)
    max_budget: float | None = Field(default=None, ge=0.01, le=10.0)
    is_public: bool | None = None
    approval_config: ApprovalConfigUpdate | None = None
    collaboration_config: CollaborationConfigUpdate | None = None
    prompt_template_id: str | None = Field(default=None, max_length=64)
    prompt_version_pinned: int | None = Field(default=None, ge=1)
    prompt_template_values: dict[str, str] | None = None
    # null clears it (structured output off).
    # Put the owner's notes (Memory tab) in front of the model on every run.
    memory_notes: bool | None = None
    # Let the agent remember the people it talks to (only people signed in to the web app).
    memory_people: bool | None = None
    output_schema: dict[str, Any] | None = None
    guardrails: GuardrailsConfig | None = None

    @field_validator("output_schema")
    @classmethod
    def valid_output_schema(cls, v: dict | None) -> dict | None:
        return _check_output_schema(v)

    @field_validator("prompt_template_values")
    @classmethod
    def cap_prompt_values(cls, v: dict[str, str] | None) -> dict[str, str] | None:
        from app.schemas.prompt_template import MAX_VAR_VALUE_LEN, MAX_VARIABLES
        if v is None:
            return None
        if len(v) > MAX_VARIABLES:
            raise ValueError(f"Too many values (max {MAX_VARIABLES})")
        for name, val in v.items():
            if len(name) > 50 or len(val) > MAX_VAR_VALUE_LEN:
                raise ValueError(f"Value of '{name[:50]}' is too long (max {MAX_VAR_VALUE_LEN} characters)")
        return v


class AgentOut(BaseModel):
    id: str
    org_id: str | None = None
    # The plan this agent's features go by for the caller (core/agent_access.plan_of):
    # its organization's while active, else the caller's own. Set by GET /agents/{id}.
    plan: str | None = None
    # Your access to it (core/agent_access): use / automate / manage. Set by
    # GET /agents/{id} and the list; the rest only by GET /agents/{id}: where it
    # comes from — "owner", "role" (owner / admin of its organization: access_role),
    # "share" (shared_by whom, shared_at when).
    access: str | None = None
    access_via: str | None = None
    access_role: str | None = None
    shared_by: str | None = None
    shared_at: str | None = None
    name: str
    description: str | None
    system_prompt: str
    model_preference: str
    tools: list[str]
    approval_config: ApprovalConfigUpdate | None = None
    collaboration_config: CollaborationConfigUpdate | None = None
    max_steps: int
    max_budget: float
    is_public: bool
    clone_count: int
    version: int
    total_runs: int
    success_rate: float
    # When a run of it last finished; list only: its failed runs in the last 7 days.
    last_run_at: datetime | None = None
    recent_failed: int = 0
    prompt_template_id: str | None = None
    prompt_version_pinned: int | None = None
    prompt_template_values: dict[str, str] | None = None
    output_schema: dict[str, Any] | None = None
    guardrails: GuardrailsConfig | None = None
    memory_notes: bool = False
    memory_people: bool = False
    # A multi-step agent's steps, each agent step with its agent's name.
    pipeline: list[dict[str, Any]] | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# The most step agents one export may carry (20 steps, up to 5 agents in a parallel step).
MAX_EXPORTED_STEP_AGENTS = 50


class StepAgentExport(AgentCreate):
    """A single-step agent carried inside the export of a multi-step agent."""
    pipeline: None = None
    is_public: Literal[False] = False
    org_agent: Literal[False] = False


class ExportedNote(BaseModel):
    content: str = Field(min_length=1, max_length=1_000)
    pinned: bool = False


class AgentExport(AgentCreate):
    """Portable agent configuration for import/export.

    Inherits all validation from AgentCreate (name length, system_prompt limit,
    tool count cap, max_steps/max_budget ranges).  Adds export_version for
    forward-compatible schema evolution.  org_agent is forced False so imports
    are always personal agents.

    A multi-step agent travels with the agents its steps run: `step_agents`
    holds them under made-up keys, and each step's `agent_id` is one of those
    keys (never an id of the account it was exported from).
    """
    export_version: Literal[1] = 1
    org_agent: bool = False
    step_agents: dict[str, StepAgentExport] | None = Field(default=None, max_length=MAX_EXPORTED_STEP_AGENTS)
    # Memory: the owner's notes and the two switches. Never what the agent
    # remembers about people — that stays with the account it was said to.
    memory_notes: bool = False
    memory_people: bool = False
    notes: list[ExportedNote] | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def notes_fit(self):
        if not self.notes:
            return self
        if self.pipeline:
            raise ValueError("an agent with steps has no notes of its own")
        if sum(n.pinned for n in self.notes) > 5:
            raise ValueError("at most 5 notes can be used on every run")
        seen: set[str] = set()
        unique = []
        for note in self.notes:
            key = note.content.strip().lower()
            if key and key not in seen:
                seen.add(key)
                unique.append(ExportedNote(content=note.content.strip(), pinned=note.pinned))
        self.notes = unique
        return self

    @model_validator(mode="after")
    def steps_name_the_agents_carried(self):
        if not self.pipeline:
            if self.step_agents:
                raise ValueError("step_agents is only for an agent with steps")
            return self
        carried = self.step_agents or {}
        for step in self.pipeline:
            for ref in (step, *(step.branches or [])):
                if ref.agent_id and ref.agent_id not in carried:
                    raise ValueError(f"step {step.step_number} names an agent that is not in step_agents")
        return self
