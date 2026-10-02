from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

MAX_EVAL_CASES = 50
MAX_ASSERTIONS_PER_CASE = 10

# retrieves_source / cites_source: value is a document name or "file › section"
# fragment (case-insensitive) — retrieval hit@k and citation accuracy for
# agents with knowledge bases.
AssertionType = Literal["contains", "not_contains", "equals", "regex", "judge", "retrieves_source", "cites_source"]
_VALUE_TYPES = {"contains", "not_contains", "equals", "regex", "retrieves_source", "cites_source"}


class Assertion(BaseModel):
    type: AssertionType
    # value for deterministic checks; criteria (rubric) for judge
    value: str = Field(default="", max_length=2000)
    criteria: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def check_fields(self):
        if self.type in _VALUE_TYPES and not self.value.strip():
            raise ValueError(f"assertion type '{self.type}' requires a non-empty value")
        if self.type == "judge" and not self.criteria.strip():
            raise ValueError("judge assertion requires non-empty criteria")
        return self


class EvalCaseDef(BaseModel):
    input: str = Field(min_length=1, max_length=10000)
    assertions: list[Assertion] = Field(min_length=1, max_length=MAX_ASSERTIONS_PER_CASE)


class EvalSuiteCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    cases: list[EvalCaseDef] = Field(min_length=1, max_length=MAX_EVAL_CASES)


class EvalSuiteUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    cases: list[EvalCaseDef] | None = Field(default=None, min_length=1, max_length=MAX_EVAL_CASES)


class EvalSuiteOut(BaseModel):
    id: str
    agent_id: str
    name: str
    description: str | None
    cases: list[dict[str, Any]]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class EvalRunCreate(BaseModel):
    # Optional baseline eval-run to diff against for regression detection.
    baseline_run_id: str | None = Field(default=None, max_length=64)


class EvalRunOut(BaseModel):
    id: str
    suite_id: str
    agent_id: str
    status: str
    baseline_run_id: str | None = None
    total_cases: int
    completed_cases: int
    passed: int
    failed: int
    avg_score: float | None = None
    total_cost: float | None = None
    total_credits_used: int
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class EvalCaseResultOut(BaseModel):
    id: str
    case_index: int
    run_id: str | None = None
    input: str
    output: str | None = None
    passed: bool
    score: float | None = None
    judge_reasoning: str | None = None
    assertions: list[dict[str, Any]] | None = None
    status: str | None = None
    total_cost: float | None = None
    duration_ms: int | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class EvalRunDetailOut(EvalRunOut):
    case_results: list[EvalCaseResultOut] = Field(default_factory=list)
    # Per-case regression vs baseline: {case_index: "regressed"|"fixed"|"same"}
    regressions: dict[int, str] = Field(default_factory=dict)
