from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, computed_field, model_validator

MAX_EVAL_CASES = 50
MAX_ASSERTIONS_PER_CASE = 10

# retrieves_source / cites_source: value is a document name or "file › section"
# fragment (case-insensitive) — retrieval hit@k and citation accuracy for
# agents with knowledge bases.
# faithfulness (Deep Research cases): share of cited claims the cited sources'
# evidence supports; value = minimum score to pass (0–1, default 0.8).
# contains / not_contains match whole words ("approved" is not in "disapproved");
# contains_text / not_contains_text match any part of the text.
AssertionType = Literal[
    "contains", "not_contains", "contains_text", "not_contains_text", "equals", "regex", "judge",
    "retrieves_source", "cites_source", "faithfulness",
]
_VALUE_TYPES = {"contains", "not_contains", "contains_text", "not_contains_text", "equals", "regex",
                "retrieves_source", "cites_source"}
# Model-judged assertions in one case (each is a paid model call).
MAX_JUDGES_PER_CASE = 5
# Judge calls on the platform's keys are billed: one credit per this many.
JUDGE_CALLS_PER_CREDIT = 10
# A suite runs sequentially inside one task (run_eval soft limit 3000 s), so
# research cases — minutes each — are capped, and deep research isn't offered.
MAX_RESEARCH_CASES = 10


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
        if self.type == "regex":
            import regex as timed_regex
            if len(self.value) > 500:
                raise ValueError("a regex can be up to 500 characters")
            try:
                timed_regex.compile(self.value)
            except timed_regex.error as exc:
                raise ValueError(f"invalid regex: {exc}")
        if self.type == "faithfulness" and self.value.strip():
            try:
                score = float(self.value)
            except ValueError:
                raise ValueError("faithfulness value is the minimum score, a number from 0 to 1")
            if not 0 <= score <= 1:
                raise ValueError("faithfulness value is the minimum score, a number from 0 to 1")
        return self


class EvalCaseResearch(BaseModel):
    """Run the case as Deep Research (the output is the report)."""

    depth: Literal["quick", "standard"] = "quick"


class EvalCaseDef(BaseModel):
    # Fixed for the life of the case (given by the server when missing): an eval
    # compares a case with the same case, whatever its position.
    id: str | None = Field(default=None, pattern=r"^[a-z0-9]{4,16}$")
    input: str = Field(min_length=1, max_length=10000)
    assertions: list[Assertion] = Field(min_length=1, max_length=MAX_ASSERTIONS_PER_CASE)
    research: EvalCaseResearch | None = None

    @model_validator(mode="after")
    def few_judges(self):
        if sum(1 for a in self.assertions if a.type in ("judge", "faithfulness")) > MAX_JUDGES_PER_CASE:
            raise ValueError(f"a case can have up to {MAX_JUDGES_PER_CASE} model-judged assertions")
        return self

    @model_validator(mode="after")
    def faithfulness_needs_research(self):
        if self.research is None and any(a.type == "faithfulness" for a in self.assertions):
            raise ValueError("faithfulness assertions apply to Deep Research cases only")
        return self


def _give_ids(cases: list[EvalCaseDef] | None) -> None:
    import secrets
    if not cases:
        return
    seen: set[str] = set()
    for case in cases:
        if case.id is None:
            case.id = secrets.token_hex(4)
        if case.id in seen:
            raise ValueError(f"two cases have the id {case.id}")
        seen.add(case.id)


def _cap_research_cases(cases: list[EvalCaseDef] | None) -> list[EvalCaseDef] | None:
    if cases and sum(1 for c in cases if c.research) > MAX_RESEARCH_CASES:
        raise ValueError(f"a suite can have at most {MAX_RESEARCH_CASES} Deep Research cases")
    return cases


class EvalSuiteCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    # Run by itself after every change to the agent.
    auto_run: bool = False
    cases: list[EvalCaseDef] = Field(min_length=1, max_length=MAX_EVAL_CASES)

    @model_validator(mode="after")
    def research_cap(self):
        _cap_research_cases(self.cases)
        _give_ids(self.cases)
        return self


class EvalSuiteUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    auto_run: bool | None = None
    cases: list[EvalCaseDef] | None = Field(default=None, min_length=1, max_length=MAX_EVAL_CASES)

    @model_validator(mode="after")
    def research_cap(self):
        _cap_research_cases(self.cases)
        _give_ids(self.cases)
        return self


class EvalSuiteOut(BaseModel):
    id: str
    agent_id: str
    name: str
    description: str | None
    cases: list[dict[str, Any]]
    revision: int = 1
    auto_run: bool = False
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CaseFromRun(BaseModel):
    """Turn a run into a test case: its task becomes the input, its answer the
    reference a judge compares future answers with. Into an existing suite
    (suite_id) or a new one (suite_name)."""
    run_id: str = Field(min_length=1, max_length=64)
    suite_id: str | None = Field(default=None, max_length=64)
    suite_name: str | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode="after")
    def one_target(self):
        if bool(self.suite_id) == bool(self.suite_name):
            raise ValueError("give either suite_id or suite_name")
        return self


# What can be tested before it is saved: the settings of the agent form that
# change its answers. (Constraints as in schemas/agent.py AgentUpdate.)
DRAFT_FIELDS = ("system_prompt", "model_preference", "tools", "max_steps", "max_budget")


class AgentDraft(BaseModel):
    model_config = {"extra": "forbid"}

    system_prompt: str | None = Field(default=None, min_length=1, max_length=50000)
    model_preference: str | None = Field(default=None, min_length=1, max_length=100)
    tools: list[Annotated[str, Field(max_length=100)]] | None = Field(default=None, max_length=20)
    max_steps: int | None = Field(default=None, ge=1, le=50)
    max_budget: float | None = Field(default=None, ge=0.01, le=10.0)


class EvalRunCreate(BaseModel):
    # Optional baseline eval-run to diff against for regression detection.
    baseline_run_id: str | None = Field(default=None, max_length=64)
    # Test these settings instead of the saved ones (nothing is saved).
    draft: AgentDraft | None = None
    # Cases run at once; the plan caps it (workers/eval_runner.py).
    concurrency: int = Field(default=3, ge=1, le=10)
    # Run each case 1 or 3 times: with 3, a case whose runs disagree is "flaky".
    repeats: Literal[1, 3] = 1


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

    concurrency: int = 3
    judge_calls: int = 0
    agent_version: int | None = None
    suite_revision: int | None = None
    repeats: int = 1
    flaky: int = 0
    # The unsaved settings tested — read, not listed (a prompt can be 50,000
    # characters); the detail returns them.
    draft: dict[str, Any] | None = Field(default=None, exclude=True)
    model_config = {"from_attributes": True}

    @computed_field
    @property
    def draft_fields(self) -> list[str]:
        """Unsaved settings were tested: which ones."""
        return [f for f in DRAFT_FIELDS if f in (self.draft or {})]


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

    attempt: int = 0
    case_id: str | None = None
    # The case as it was run: what each check expected (its assertions, in
    # the order of `assertions` above).
    case_def: dict[str, Any] | None = None
    model_config = {"from_attributes": True}


class EvalRunDetailOut(EvalRunOut):
    case_results: list[EvalCaseResultOut] = Field(default_factory=list)
    # Per-case regression vs baseline: {case_index: "regressed"|"fixed"|"same"|"flaky"}
    regressions: dict[int, str] = Field(default_factory=dict)
    # What it was compared with: {id, agent_version, suite_revision, created_at}.
    baseline: dict[str, Any] | None = None
    # The baseline's answer to each case (first run of it), by this eval's case_index.
    baseline_outputs: dict[int, str] = Field(default_factory=dict)
    # The unsaved settings that were tested (only those that differed).
    draft: dict[str, Any] | None = Field(default=None, exclude=False)
