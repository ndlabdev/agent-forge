"""The steps of a multi-step agent (Agent.pipeline)."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.core import pipeline_refs

MAX_STEPS = 20

# Max agents that may run concurrently in a single parallel step. Bounds the
# fan-out's concurrent DB connections + LLM calls and keeps wall-clock small.
MAX_PARALLEL_BRANCHES = 5


class ParallelBranch(BaseModel):
    agent_id: str = Field(min_length=1, max_length=64)
    task_template: str = Field(min_length=1, max_length=10000)


class StepResearch(BaseModel):
    """Run this agent step as Deep Research: the step's result is the report."""

    depth: Literal["quick", "standard", "deep"] = "quick"


class WhenDef(BaseModel):
    """Only run the step when this holds; otherwise it is skipped and the run goes on."""

    # What is looked at: a reference to a step above (core/pipeline_refs.py), without braces.
    source: str = Field(min_length=1, max_length=200)
    operator: Literal["is", "is_not", "contains", "not_contains", "has_result", "no_result"]
    value: str = Field(default="", max_length=1000)


class ApprovalStepDef(BaseModel):
    """Pause the run until a person approves or rejects."""

    # An optional question. Left empty, the person is shown the latest result above.
    message_template: str = Field(default="", max_length=2000)
    timeout_seconds: int = Field(default=3600, ge=60, le=86400)
    # The step a rejection goes back to (its id); omitted → the run stops. A
    # request nobody answers in time always stops it.
    on_reject: str | None = Field(default=None, max_length=16)
    # Accepted on the way in: the same, by step number.
    on_reject_step: int | None = Field(default=None, ge=1)


class PipelineStepDef(BaseModel):
    # Fixed for the life of the step: what other steps name it by. Given by the server when missing.
    id: str | None = Field(default=None, max_length=16)
    # Shown instead of the agent's name when set.
    name: str | None = Field(default=None, max_length=60)
    # Its place in the list, starting at 1 — set by the server from the order of the steps.
    step_number: int | None = Field(default=None, ge=1)
    step_type: Literal["agent", "parallel", "approval"] = "agent"
    # Agent fields
    agent_id: str | None = None
    task_template: str | None = Field(default=None, max_length=10000)
    on_error: Literal["stop", "continue"] = "stop"
    research: StepResearch | None = None
    # Parallel fields
    branches: list[ParallelBranch] | None = Field(default=None, max_length=MAX_PARALLEL_BRANCHES)
    # Approval fields
    approval: ApprovalStepDef | None = None
    # Any step
    when: WhenDef | None = None

    @model_validator(mode="before")
    @classmethod
    def earlier_spellings(cls, data):
        if isinstance(data, dict):
            if data.get("step_type") == "condition":
                raise ValueError(
                    "condition steps were replaced: put \"when\" on the step that should only run sometimes")
            if data.get("on_error") == "skip":
                data = {**data, "on_error": "continue"}
        return data

    @model_validator(mode="after")
    def validate_step_fields(self):
        if self.id is not None and not pipeline_refs.ID.fullmatch(self.id):
            raise ValueError("a step id is 4 to 16 lowercase letters and digits")
        if self.name is not None:
            self.name = self.name.strip() or None
        if self.step_type == "agent":
            if not self.agent_id or not self.task_template:
                raise ValueError("agent_id and task_template are required for agent steps")
        elif self.research is not None:
            raise ValueError("research applies to agent steps only")
        elif self.step_type == "parallel":
            if not self.branches or len(self.branches) < 2:
                raise ValueError("parallel steps require at least 2 branches")
        elif self.step_type == "approval":
            if not self.approval:
                self.approval = ApprovalStepDef()
        return self


def _earlier(ref: pipeline_refs.Ref, position: int, place: dict[str, int], steps: list[PipelineStepDef],
             what: str) -> None:
    """A step may only use what the steps above it produce."""
    number = position + 1
    if ref.kind == "previous":
        if position == 0:
            raise ValueError(f"Step {number}: {what} uses the previous step, but this is the first step")
        return
    if ref.kind != "step":
        return
    if ref.step_id not in place:
        raise ValueError(f"Step {number}: {what} uses a step that no longer exists")
    target = place[ref.step_id]
    if target >= position:
        raise ValueError(f"Step {number}: {what} uses step {target + 1}, which runs later")
    named = steps[target]
    if ref.branch is not None and (named.step_type != "parallel" or not 1 <= ref.branch <= len(named.branches or [])):
        raise ValueError(f"Step {number}: {what} names agent {ref.branch} of step {target + 1}, which has no such agent")
    if ref.field is not None and named.step_type != "agent":
        raise ValueError(f"Step {number}: {what} reads a field of step {target + 1}, which is not an agent step")


def validate_steps(steps: list[PipelineStepDef]) -> list[PipelineStepDef]:
    """Give every step its id and its number, turn references written by
    number into references by id, and refuse what could not run: a reference
    to a step that is gone or that runs later, an approval with nothing to
    approve, a rejection that goes forward."""
    if not steps:
        return steps
    # References by number mean the numbers the steps came with — or, without them, their order.
    given = [s.step_number for s in steps]
    numbered = all(n is not None for n in given) and len(set(given)) == len(steps)
    for step in steps:
        step.id = step.id or pipeline_refs.new_id()
    if len({s.id for s in steps}) != len(steps):
        raise ValueError("Each step needs its own id")
    id_of_number = {(given[i] if numbered else i + 1): step.id for i, step in enumerate(steps)}
    place = {step.id: i for i, step in enumerate(steps)}

    def by_id(text: str, position: int, what: str) -> str:
        try:
            return pipeline_refs.to_ids(text, id_of_number)
        except pipeline_refs.RefError as exc:
            raise ValueError(f"Step {position + 1}: {what} {exc}") from exc

    for position, step in enumerate(steps):
        step.step_number = position + 1
        templates: list[tuple[str, str]] = []
        if step.step_type == "agent" and step.task_template:
            step.task_template = by_id(step.task_template, position, "the task")
            templates.append((step.task_template, "the task"))
        for branch in (step.branches or []) if step.step_type == "parallel" else []:
            branch.task_template = by_id(branch.task_template, position, "a task")
            templates.append((branch.task_template, "a task"))
        if step.step_type == "approval" and step.approval:
            approval = step.approval
            if position == 0:
                raise ValueError("Step 1: an approval needs a step above it — there is nothing to approve yet")
            approval.message_template = by_id(approval.message_template, position, "the question")
            templates.append((approval.message_template, "the question"))
            if approval.on_reject is None and approval.on_reject_step is not None:
                if approval.on_reject_step not in id_of_number:
                    raise ValueError(f"Step {position + 1}: a rejection goes back to step "
                                     f"{approval.on_reject_step}, which doesn't exist")
                approval.on_reject = id_of_number[approval.on_reject_step]
            approval.on_reject_step = None
            if approval.on_reject is not None:
                if approval.on_reject not in place:
                    raise ValueError(f"Step {position + 1}: a rejection goes back to a step that no longer exists")
                if place[approval.on_reject] >= position:
                    raise ValueError(f"Step {position + 1}: a rejection can only go back to a step above it")
                if steps[place[approval.on_reject]].step_type == "approval":
                    raise ValueError(f"Step {position + 1}: a rejection goes back to a step that does work, not to another approval")
        if step.when:
            source = by_id("{{" + pipeline_refs.bare(step.when.source) + "}}", position, "its condition")
            ref = pipeline_refs.parse(pipeline_refs.bare(source))
            if ref is None or ref.kind != "step":
                raise ValueError(f"Step {position + 1}: its condition must look at a step above it")
            _earlier(ref, position, place, steps, "its condition")
            step.when.source = ref.text()
            if step.when.operator in pipeline_refs.VALUE_LESS:
                step.when.value = ""
            elif not step.when.value.strip():
                raise ValueError(f"Step {position + 1}: its condition needs something to compare with")
        for text, what in templates:
            for ref in pipeline_refs.refs_in(text):
                _earlier(ref, position, place, steps, what)
    return steps


def has_approval_step(steps: list[dict] | None) -> bool:
    """Whether a run of these steps can stop to wait for a person."""
    return any(step.get("step_type") == "approval" for step in steps or [])
