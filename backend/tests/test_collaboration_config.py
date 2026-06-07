"""Unit tests for agent-to-agent collaboration config (L0 foundation).

Pure-logic: validates the CollaborationConfigUpdate schema shape and the safety
constants that keep a delegation tree under the Celery soft-time-limit. Cross-
entity rules (ownership, no-self, no-approval) are enforced at the API layer and
covered by integration tests.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.collaboration import (
    COLLAB_TREE_BUDGET_SECONDS,
    MAX_CHILD_RUNS,
    MAX_DELEGATION_DEPTH,
    ORPHAN_CHILD_REAP_AFTER_SECONDS,
)
from app.core.engine import TIMEOUT_SECONDS
from app.schemas.collaboration import MAX_ALLOWED_AGENTS, CollaborationConfigUpdate


class TestCollaborationConfigSchema:
    def test_disabled_by_default(self):
        cfg = CollaborationConfigUpdate()
        assert cfg.enabled is False
        assert cfg.allowed_agent_ids == []
        assert cfg.pattern == "sequential"

    def test_enabled_requires_targets(self):
        with pytest.raises(ValidationError):
            CollaborationConfigUpdate(enabled=True, allowed_agent_ids=[])

    def test_enabled_with_targets_ok(self):
        cfg = CollaborationConfigUpdate(enabled=True, allowed_agent_ids=["a1", "a2"])
        assert cfg.allowed_agent_ids == ["a1", "a2"]

    def test_dedupes_preserving_order(self):
        cfg = CollaborationConfigUpdate(enabled=True, allowed_agent_ids=["a1", "a2", "a1", "a3", "a2"])
        assert cfg.allowed_agent_ids == ["a1", "a2", "a3"]

    def test_rejects_unknown_pattern(self):
        with pytest.raises(ValidationError):
            CollaborationConfigUpdate(enabled=True, allowed_agent_ids=["a1"], pattern="debate")

    def test_allowlist_capped(self):
        with pytest.raises(ValidationError):
            CollaborationConfigUpdate(
                enabled=True,
                allowed_agent_ids=[f"a{i}" for i in range(MAX_ALLOWED_AGENTS + 1)],
            )

    def test_disabled_allows_empty_targets(self):
        cfg = CollaborationConfigUpdate(enabled=False, allowed_agent_ids=[])
        assert cfg.enabled is False


class TestSafetyConstants:
    def test_root_deadline_under_celery_soft_limit(self):
        # The root run orchestrates the whole tree inline within one Celery task;
        # its engine timeout must stay under the Celery soft_time_limit (600s).
        assert TIMEOUT_SECONDS + COLLAB_TREE_BUDGET_SECONDS < 600

    def test_tree_budget_exceeds_single_child_engine_timeout(self):
        # The delegate tool waits COLLAB_TREE_BUDGET_SECONDS for a child; it must
        # exceed a leaf child's own engine timeout so a running child is never
        # cancelled prematurely.
        assert COLLAB_TREE_BUDGET_SECONDS > TIMEOUT_SECONDS

    def test_depth_is_bounded(self):
        assert 1 <= MAX_DELEGATION_DEPTH <= 3

    def test_child_cap_is_positive(self):
        assert MAX_CHILD_RUNS >= 1

    def test_reap_threshold_exceeds_celery_hard_limit(self):
        # The orphan reaper must never touch a still-running tree: its threshold
        # must exceed the Celery hard time-limit (660s) under which any live root
        # task is already dead.
        assert ORPHAN_CHILD_REAP_AFTER_SECONDS > 660
