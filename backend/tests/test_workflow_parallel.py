"""Unit tests for parallel workflow steps (schema + agent-id collection).

Pure logic. The execution path (asyncio.gather of child runs, identity-map-safe
result reads, credit rollup, on_error) is covered by real-DB smoke tests.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.api.v1.workflows import _collect_agent_ids
from app.schemas.workflow import (
    MAX_PARALLEL_BRANCHES,
    WorkflowCreate,
    WorkflowStepDef,
)


def _branch(a: str) -> dict:
    return {"agent_id": a, "task_template": f"do {{{{input}}}} with {a}"}


class TestParallelStepSchema:
    def test_valid_parallel_step(self):
        s = WorkflowStepDef(step_number=1, step_type="parallel", branches=[_branch("a"), _branch("b")])
        assert len(s.branches) == 2

    def test_requires_at_least_two_branches(self):
        with pytest.raises(ValidationError):
            WorkflowStepDef(step_number=1, step_type="parallel", branches=[_branch("a")])

    def test_requires_branches_present(self):
        with pytest.raises(ValidationError):
            WorkflowStepDef(step_number=1, step_type="parallel", branches=None)

    def test_caps_branch_count(self):
        with pytest.raises(ValidationError):
            WorkflowStepDef(
                step_number=1, step_type="parallel",
                branches=[_branch(str(i)) for i in range(MAX_PARALLEL_BRANCHES + 1)],
            )

    def test_parallel_can_be_last_step(self):
        # Only condition steps are forbidden as the last step.
        wf = WorkflowCreate(
            name="wf",
            steps=[
                {"step_number": 1, "step_type": "agent", "agent_id": "a", "task_template": "go {{input}}"},
                {"step_number": 2, "step_type": "parallel", "branches": [_branch("b"), _branch("c")]},
            ],
        )
        assert wf.steps[-1].step_type == "parallel"


class TestCollectAgentIds:
    def test_includes_parallel_branches(self):
        steps = [
            {"step_type": "agent", "agent_id": "a1", "task_template": "t"},
            {"step_type": "condition", "condition": {}},
            {"step_type": "parallel", "branches": [{"agent_id": "b1"}, {"agent_id": "b2"}]},
        ]
        assert _collect_agent_ids(steps) == ["a1", "b1", "b2"]

    def test_keeps_duplicates_for_run_counting(self):
        # A parallel step reusing an agent = two runs → the id appears twice.
        steps = [{"step_type": "parallel", "branches": [{"agent_id": "x"}, {"agent_id": "x"}]}]
        assert _collect_agent_ids(steps) == ["x", "x"]

    def test_ignores_condition_and_missing_ids(self):
        steps = [
            {"step_type": "condition", "condition": {}},
            {"step_type": "agent"},  # no agent_id
        ]
        assert _collect_agent_ids(steps) == []
