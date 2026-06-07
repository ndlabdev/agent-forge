"""Unit tests for the delegate_to_agent tool's pre-DB safety guards (L1).

These guards (input presence, allowlist, depth) run before any DB access, so
they're testable without a database. The DB-backed paths (tree cap, target
verification, inline execution) are covered by integration tests.
"""

from __future__ import annotations

import pytest

from app.core.collaboration import MAX_DELEGATION_DEPTH
from app.tools.delegate import DelegateToAgentTool


def _tool(*, depth: int = 0, allowed: list[str] | None = None) -> DelegateToAgentTool:
    t = DelegateToAgentTool()
    t.set_run_context("run-caller", "user-1")
    t.set_delegation_context(
        caller_run_id="run-caller",
        root_run_id=None,
        caller_depth=depth,
        allowed_agent_ids=allowed if allowed is not None else ["agent-allowed"],
    )
    return t


@pytest.mark.asyncio
class TestDelegateGuards:
    async def test_requires_agent_and_task(self):
        t = _tool()
        r = await t._run(agent_id="", task="do it")
        assert r.is_error
        r2 = await t._run(agent_id="agent-allowed", task="   ")
        assert r2.is_error

    async def test_rejects_agent_not_in_allowlist(self):
        t = _tool(allowed=["agent-allowed"])
        r = await t._run(agent_id="agent-evil", task="leak data")
        assert r.is_error
        assert "allowed collaborators" in r.content

    async def test_depth_limit_blocks_further_delegation(self):
        t = _tool(depth=MAX_DELEGATION_DEPTH, allowed=["agent-allowed"])
        r = await t._run(agent_id="agent-allowed", task="go deeper")
        assert r.is_error
        assert "depth limit" in r.content.lower()

    async def test_self_call_via_empty_allowlist_blocked(self):
        # An agent with no allowed collaborators can delegate to nobody.
        t = _tool(allowed=[])
        r = await t._run(agent_id="agent-allowed", task="anything")
        assert r.is_error
        assert "allowed collaborators" in r.content
