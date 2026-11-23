"""delegate_to_agent — agent-to-agent delegation tool (L1).

A coordinator agent calls this to hand a sub-task to another agent. Each call
creates a child Run (linked via parent_run_id/root_run_id/depth) and executes it
inline, reusing the full run machinery (credit reservation, engine, idempotency).

This tool is NOT user-selectable: the engine injects it only when the agent's
collaboration_config is enabled, then sets the delegation context. It never
appears in the public tool registry, so an agent can't add it via `tools[]`.

Several calls in one model turn run at the same time (fan-out) and their
results come back in order (fan-in). So the tree's limits are checked and the
child created under a lock per tree, and each child gets a deadline that
leaves its caller time to answer (core/collaboration.py).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

from sqlalchemy import and_, func, select

from app.core.collaboration import (
    CHILD_STOP_GRACE_SECONDS,
    COLLAB_TREE_BUDGET_SECONDS,
    FAN_IN_RESERVE_SECONDS,
    MAX_CHILD_RUNS,
    MAX_DELEGATION_DEPTH,
    MAX_DELEGATION_RESULT_CHARS,
    MAX_TREE_COST_USD,
    MIN_CHILD_SECONDS,
    child_deadline,
)
from app.tools.base import Tool, ToolResult

logger = logging.getLogger(__name__)


class DelegateToAgentTool(Tool):
    name = "delegate_to_agent"
    description = (
        "Delegate a self-contained sub-task to another specialised agent and get "
        "its result back. Use this when a task needs expertise different from "
        "yours. Pass the target agent_id (one of your allowed collaborators) and "
        "a clear, self-contained instruction — the sub-agent has no access to this "
        "conversation, so include all needed context in the task. Several calls in one "
        "turn run at the same time; you and the sub-agents can leave each other notes "
        "with write_shared_state / read_shared_state."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "agent_id": {
                "type": "string",
                "description": "ID of the agent to delegate to (must be an allowed collaborator).",
            },
            "task": {
                "type": "string",
                "description": "Self-contained instruction for the sub-agent.",
                "minLength": 1,
                "maxLength": 10000,
            },
        },
        "required": ["agent_id", "task"],
    }
    # Several in one turn run side by side; shared limits are enforced under a
    # lock per tree, and the instance keeps no per-call state.
    parallel_safe = True

    # Delegation context — set by the engine before execution.
    _caller_run_id: str | None = None
    _root_run_id: str | None = None
    _caller_depth: int = 0
    _allowed_agent_ids: tuple[str, ...] = ()
    # When the calling run must be done by (seconds since the epoch).
    _deadline_at: float | None = None

    def set_deadline(self, deadline_at: float) -> None:
        self._deadline_at = deadline_at

    # The caller's guardrails as they stand when the call is made
    # (guardrails.child_floor): the child keeps at least those.
    _guard_floor: Callable[[], dict | None] | None = None

    def set_guard_floor(self, floor: Callable[[], dict | None]) -> None:
        self._guard_floor = floor

    @property
    def timeout_seconds(self) -> float:  # type: ignore[override]
        """How long a call may wait: until the child's deadline, plus a grace
        for it to record its own timeout (it ends itself; this is a backstop)."""
        if self._deadline_at is None:
            return COLLAB_TREE_BUDGET_SECONDS
        return max(1.0, self._deadline_at - FAN_IN_RESERVE_SECONDS - time.time() + CHILD_STOP_GRACE_SECONDS)

    def set_delegation_context(
        self,
        *,
        caller_run_id: str,
        root_run_id: str | None,
        caller_depth: int,
        allowed_agent_ids: list[str] | tuple[str, ...] | None,
    ) -> None:
        self._caller_run_id = caller_run_id
        self._root_run_id = root_run_id
        self._caller_depth = caller_depth
        self._allowed_agent_ids = tuple(allowed_agent_ids or ())

    async def _emit_to_caller(self, event: str, data: dict[str, Any]) -> None:
        """Publish a child-run event onto the caller's stream channel. Best-effort:
        streaming must never fail the delegation."""
        try:
            from app.workers.tasks.infra import _get_redis, _publish
            conn = await _get_redis()
            await _publish(conn, f"run:{self._caller_run_id}", event, data)
        except Exception as exc:
            logger.debug("delegate_emit_failed event=%s err=%s", event, type(exc).__name__)

    async def _run(self, agent_id: str = "", task: str = "", **kwargs: Any) -> str | ToolResult:
        from app.core.database import AsyncSessionFactory
        from app.models.agent import Agent
        from app.models.run import Run, RunStatus

        agent_id = (agent_id or "").strip()
        task = (task or "").strip()
        if not agent_id or not task:
            return ToolResult(
                content="delegate_to_agent requires both 'agent_id' and a non-empty 'task'.",
                is_error=True,
            )

        # 1. Allowlist (runtime defence-in-depth — config was validated at save time).
        if agent_id not in self._allowed_agent_ids:
            return ToolResult(
                content=f"Agent '{agent_id}' is not in your allowed collaborators.",
                is_error=True,
            )

        # 2. Depth guard — block creating a child below the max depth.
        if self._caller_depth >= MAX_DELEGATION_DEPTH:
            return ToolResult(
                content=(
                    f"Delegation depth limit reached ({MAX_DELEGATION_DEPTH}); "
                    f"this agent cannot delegate further."
                ),
                is_error=True,
            )

        # Root of the tree: this run if it is the top-level coordinator.
        effective_root = self._root_run_id or self._caller_run_id

        # Time: the child must end FAN_IN_RESERVE_SECONDS before this run does.
        now = time.time()
        deadline_at = child_deadline(self._deadline_at, COLLAB_TREE_BUDGET_SECONDS + 120, now)
        if deadline_at - now < MIN_CHILD_SECONDS:
            return ToolResult(
                content=("Not enough time left for a sub-agent. Answer from the results you already have."),
                is_error=True,
            )

        async with AsyncSessionFactory() as db:
            from app.core.agent_access import delegable
            # 3. Re-verify the target: exists, active, of the run's space (its
            #    agent's organization, or the runner's own), one the runner may
            #    use, and not approval-gated (a delegated run can't pause for a human).
            target = (
                await db.execute(
                    select(Agent).where(
                        and_(
                            Agent.id == agent_id,
                            # The run's space: a personal agent is run by its owner.
                            delegable(self._user_id, self._org_id, self._user_id),
                            Agent.is_active.is_(True),
                        )
                    )
                )
            ).scalar_one_or_none()
            if target is None:
                return ToolResult(
                    content=f"Agent '{agent_id}' not found or not accessible.", is_error=True
                )
            if target.approval_config and target.approval_config.get("enabled"):
                return ToolResult(
                    content=(
                        f"Agent '{target.name}' requires human approval and cannot be "
                        f"used as a sub-agent."
                    ),
                    is_error=True,
                )

            # 4. Tree-wide limits, checked and the child created under one lock
            #    per tree: calls of one turn run at the same time, and without it
            #    each would count the others' children as not there yet.
            await _lock_tree(db, effective_root)
            in_flight = Run.status.in_((RunStatus.PENDING, RunStatus.RUNNING))
            agg = (
                await db.execute(
                    select(
                        # The runs made by the steps of a multi-step collaborator
                        # aren't sub-agent runs of their own (their cost still counts).
                        func.count().filter(Run.pipeline_step.is_(None)),
                        func.coalesce(func.sum(Run.total_cost), 0),
                        # Children still running have spent an unknown part of
                        # their budget: reserve all of it.
                        func.coalesce(func.sum(Agent.max_budget).filter(
                            Run.pipeline_step.is_(None), in_flight), 0),
                    )
                    .select_from(Run)
                    .outerjoin(Agent, Agent.id == Run.agent_id)
                    .where(Run.root_run_id == effective_root)
                )
            ).one()
            child_count = agg[0] or 0
            tree_cost = float(agg[1] or 0)
            reserved = float(agg[2] or 0)
            if child_count >= MAX_CHILD_RUNS:
                return ToolResult(
                    content=(
                        f"Collaboration limit reached ({MAX_CHILD_RUNS} sub-agent runs "
                        f"per task). Synthesise an answer from the results you already have."
                    ),
                    is_error=True,
                )
            if tree_cost >= MAX_TREE_COST_USD or tree_cost + reserved + float(target.max_budget or 0) > MAX_TREE_COST_USD:
                return ToolResult(
                    content=(
                        f"Collaboration cost budget reached (${MAX_TREE_COST_USD:.2f}, counting what the "
                        f"sub-agents still running may spend). Synthesise an answer from the results you have."
                    ),
                    is_error=True,
                )

            # 5. Create the child run (text task only — no attachments inherited).
            from app.workers.tasks import inherit_origin
            caller_origin = (await db.execute(
                select(Run.origin).where(Run.id == self._caller_run_id))).scalar_one_or_none()
            child = Run(
                agent_id=target.id,
                user_id=self._user_id,
                task=task,
                status=RunStatus.PENDING,
                origin=inherit_origin(caller_origin),
                parent_run_id=self._caller_run_id,
                root_run_id=effective_root,
                depth=self._caller_depth + 1,
                guard_floor=self._guard_floor() if self._guard_floor is not None else None,
            )
            db.add(child)
            await db.commit()  # ends the lock: the next call counts this child
            await db.refresh(child)
            child_id = child.id
            target_name = target.name

        # 6. Execute the child inline. _execute opens its own session and handles
        #    credit reservation/finalisation + idempotency. Imported lazily to
        #    avoid a tasks → engine → tools → tasks import cycle.
        from app.workers.tasks.agent_run import _execute

        logger.info(
            "delegate_start caller=%s child=%s agent=%s depth=%d",
            self._caller_run_id, child_id, agent_id, self._caller_depth + 1,
        )
        await self._emit_to_caller(
            "child_run_start",
            {"child_run_id": child_id, "agent_id": agent_id, "agent_name": target_name,
             "depth": self._caller_depth + 1, "task": task[:200]},
        )
        try:
            await _execute(child_id, deadline_at=deadline_at)
        except Exception as exc:  # never let a child failure crash the coordinator
            logger.warning("delegate_exec_error child=%s err=%s", child_id, type(exc).__name__)

        # 7. Read the child's outcome (extract values while the session is open
        #    to avoid touching a detached ORM instance after close).
        async with AsyncSessionFactory() as db:
            child = (await db.execute(select(Run).where(Run.id == child_id))).scalar_one_or_none()
            if child is None:
                child_status = None
                child_result = ""
                child_error = ""
                child_credits = 0
            else:
                child_status = child.status
                child_result = child.result or ""
                child_error = child.error_message or ""
                child_credits = child.credits_used or 0

        await self._emit_to_caller(
            "child_run_done",
            {"child_run_id": child_id, "agent_name": target_name,
             "status": child_status or "error", "credits_used": child_credits},
        )

        if child_status is None:
            return ToolResult(content="Sub-agent run disappeared unexpectedly.", is_error=True)
        if child_status == RunStatus.TIMEOUT:
            return ToolResult(
                content=(f"Sub-agent '{target_name}' ran out of time and stopped without an answer. "
                         "Answer from the other results you have."),
                is_error=True, metadata={"child_run_id": child_id},
            )
        if child_status != RunStatus.SUCCESS:
            return ToolResult(
                content=(
                    f"Sub-agent '{target_name}' did not succeed (status: {child_status}). "
                    f"{child_error[:500]}"
                ),
                is_error=True,
            )

        result_text = child_result.strip()
        if len(result_text) > MAX_DELEGATION_RESULT_CHARS:
            result_text = result_text[:MAX_DELEGATION_RESULT_CHARS] + "\n\n[sub-agent result truncated]"

        return ToolResult(
            content=f"Result from sub-agent '{target_name}':\n{result_text}",
            metadata={"child_run_id": child_id},
        )


async def _lock_tree(db: Any, root_run_id: str) -> None:
    """Hold the tree's admission lock until this transaction ends (Postgres;
    SQLite runs one writer at a time anyway)."""
    conn = await db.connection()
    if conn.dialect.name == "postgresql":
        from sqlalchemy import text
        await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
                         {"k": f"delegation-tree:{root_run_id}"})
