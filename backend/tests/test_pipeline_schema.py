"""Parallel steps of a multi-step agent: what the schema accepts.

Running them (concurrent child runs, credit rollup, on_error) is covered by
tests/test_pipeline_exec_pg.py; which agents a step may name, by
tests/test_pipeline_api_pg.py.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.agent import AgentCreate
from app.schemas.pipeline import MAX_PARALLEL_BRANCHES, PipelineStepDef


def _branch(a: str) -> dict:
    return {"agent_id": a, "task_template": f"do {{{{input}}}} with {a}"}


class TestParallelStepSchema:
    def test_valid_parallel_step(self):
        s = PipelineStepDef(step_number=1, step_type="parallel", branches=[_branch("a"), _branch("b")])
        assert len(s.branches) == 2

    def test_requires_at_least_two_branches(self):
        with pytest.raises(ValidationError):
            PipelineStepDef(step_number=1, step_type="parallel", branches=[_branch("a")])

    def test_requires_branches_present(self):
        with pytest.raises(ValidationError):
            PipelineStepDef(step_number=1, step_type="parallel", branches=None)

    def test_caps_branch_count(self):
        with pytest.raises(ValidationError):
            PipelineStepDef(
                step_number=1, step_type="parallel",
                branches=[_branch(str(i)) for i in range(MAX_PARALLEL_BRANCHES + 1)],
            )

    def test_parallel_can_be_last_step(self):
        # Only condition steps are forbidden as the last step.
        agent = AgentCreate(
            name="agent",
            pipeline=[
                {"step_number": 1, "step_type": "agent", "agent_id": "a", "task_template": "go {{input}}"},
                {"step_number": 2, "step_type": "parallel", "branches": [_branch("b"), _branch("c")]},
            ],
        )
        assert agent.pipeline[-1].step_type == "parallel"


class TestConditionPattern:
    def test_a_pattern_that_never_finishes_counts_as_no_match(self, monkeypatch):
        import time

        from app.workers import tasks
        monkeypatch.setattr(tasks, "_CONDITION_REGEX_SECONDS", 0.2)
        started = time.monotonic()
        assert tasks._evaluate_condition("a" * 40 + "!", "regex_match", r"^(a+)+$") is False
        assert time.monotonic() - started < 3
        assert tasks._evaluate_condition("order #4521 shipped", "regex_match", r"#\d{4}") is True
        assert tasks._evaluate_condition("x", "regex_match", "(") is False
