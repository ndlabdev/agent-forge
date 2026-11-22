"""Human in the loop: which tool calls wait for a person, pausing a run on an
approval (the snapshot its resume continues from), and — when the run can't
pause — waiting for the decision inline."""
import asyncio
import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.engine.redaction import _sanitize_tool_input
from app.core.engine.state import RunContext, RunState
from app.core.run_state import SNAPSHOT_VERSION, check_size, dump_messages
from app.models.agent import Agent
from app.models.approval_request import ApprovalRequest, ApprovalStatus
from app.models.run import Run

if TYPE_CHECKING:
    from app.core.engine.tool_executor import ToolStep

logger = logging.getLogger(__name__)


def approval_settings(agent: Agent, dry_run_tools: bool) -> tuple[set[str], int]:
    """The tools that wait for a person, and how long a request stays open."""
    if agent.approval_config and agent.approval_config.get("enabled") and not dry_run_tools:
        return (
            set(agent.approval_config.get("tools", [])),
            int(agent.approval_config.get("timeout_seconds", 300)),
        )
    return set(), 300


def snapshot(ctx: RunContext, state: RunState, step: "ToolStep", index: int, approval_id: str) -> dict[str, Any]:
    """Everything a resume needs to continue the run at calls[index] of *step*
    (RunState.restore reads it back). Raises SnapshotError when it can't be stored."""
    toolset = ctx.toolset
    saved = {
        "v": SNAPSHOT_VERSION,
        "model": ctx.model,
        "tool_names": toolset.snapshot_tool_names,
        "delegate": toolset.delegate_info,
        "kb_ids": toolset.kb_ids,
        "sources": toolset.registry.to_state(),
        "retrieval_usage": toolset.retrieval_usage.to_dict(),
        "last_citations": state.last_citations,
        "effective_system": state.effective_system,
        "past_context": state.past_context,
        "messages": dump_messages(state.messages),
        "steps": state.steps,
        "generated_attachments": state.generated_attachments,
        "total_tokens": state.total_tokens,
        "total_cost": state.total_cost,
        "tool_call_count": state.tool_call_count,
        "last_text": state.last_text,
        "output_schema": ctx.output_schema,
        "repairs": state.repairs,
        "guardrails_config": ctx.guard_config,
        "guard": ctx.guard.to_state() if ctx.guard is not None else None,
        "pending": {
            "step_num": step.num,
            "step_record": step.record,
            "assistant_message": dump_messages([step.assistant_message])[0],
            "tool_calls": [{"id": c.id, "name": c.name, "input": c.input} for c in step.calls],
            "results": step.results,
            "index": index,
            "approval_id": approval_id,
        },
    }
    check_size(saved)
    return saved


async def wait_for_approval(
    run: Run, agent: Agent, db: AsyncSession,
    step: int, tool_name: str, tool_input: dict,
    timeout: int, emit_fn: Callable,
) -> str:
    """Create approval request, notify user, wait for decision via Redis pub/sub."""
    from app.core.database import AsyncSessionFactory
    from app.core.redis_client import get_redis
    from app.models.notification import Notification

    # Use separate session to avoid committing unrelated ORM state from engine
    async with AsyncSessionFactory() as approval_db:
        from app.core.agent_access import approval_for_managers
        from app.core.tool_label import tool_label
        label = await tool_label(approval_db, tool_name)
        approval = ApprovalRequest(
            run_id=run.id,
            user_id=run.user_id,
            agent_id=agent.id,
            step=step,
            tool_name=tool_name,
            tool_input=_sanitize_tool_input(tool_input),
            timeout_seconds=timeout,
            # Someone who only uses the agent doesn't approve their own run.
            for_managers=await approval_for_managers(approval_db, run.user_id, agent),
        )
        approval_db.add(approval)
        if approval.for_managers:
            notification = Notification(
                user_id=run.user_id, agent_id=agent.id, run_id=run.id, event="approval_waiting",
                title=f"Waiting for approval: {label}"[:200],
                body=f"'{agent.name}' wants to use {label}. Its managers decide; the run goes on once they do."[:500],
            )
        else:
            notification = Notification(
                user_id=run.user_id,
                agent_id=agent.id,
                run_id=run.id,
                event="approval_needed",
                title=f"Approval needed: {label}"[:200],
                body=f"Agent '{agent.name}' wants to use {label}. Review and approve or reject."[:500],
            )
        approval_db.add(notification)
        await approval_db.commit()
        await approval_db.refresh(approval)
        approval_id = approval.id

        # Bell + Web Push (lazy import: workers.tasks imports this module).
        from app.workers.tasks.notifications import (
            _notify_approval_needed,
            _notify_managers,
        )
        if approval.for_managers:
            await _notify_managers(approval_db, run, agent, approval_id=approval_id, tool_name=label)
        else:
            await _notify_approval_needed(
                approval_db, user_id=run.user_id, agent_name=agent.name, run_id=run.id,
                approval_id=approval_id, tool_name=label,
                notification_id=notification.id,
            )

    event = {
        "approval_id": approval_id,
        "step": step,
        "tool": tool_name,
        "input": _sanitize_tool_input(tool_input),
        "timeout_seconds": timeout,
    }
    await emit_fn("approval_needed", event)
    if run.root_run_id and run.root_run_id != run.id:
        # A step's or a helper agent's run waits here: said on the run it
        # serves too — the chat or page someone is following
        # (GET /approvals?run_id= lists it there).
        from app.workers.tasks.infra import _get_redis, _publish
        try:
            await _publish(await _get_redis(), f"run:{run.root_run_id}", "approval_needed",
                           {**event, "run_id": run.id})
        except Exception:
            logger.warning("approval_root_notice_failed run=%s", run.id, exc_info=True)
    logger.info("approval_requested run=%s tool=%s approval=%s", run.id, tool_name, approval_id)

    # Wait for decision via Redis pub/sub with enforced timeout
    channel = f"approval:{run.id}:{approval_id}"
    redis = await get_redis()
    async with redis.pubsub() as ps:
        await ps.subscribe(channel)
        try:
            async with asyncio.timeout(timeout):
                async for message in ps.listen():
                    if message["type"] != "message":
                        continue
                    decision = message["data"]
                    if isinstance(decision, bytes):
                        decision = decision.decode()
                    if decision in (ApprovalStatus.APPROVED, ApprovalStatus.REJECTED):
                        return decision
        except TimeoutError:
            pass
        finally:
            await ps.unsubscribe(channel)

    # Timeout — mark as expired using separate session. Conditional on
    # still-pending so a decision that landed at the last moment isn't
    # overwritten.
    async with AsyncSessionFactory() as expire_db:
        from sqlalchemy import update
        await expire_db.execute(
            update(ApprovalRequest)
            .where(
                ApprovalRequest.id == approval_id,
                ApprovalRequest.status == ApprovalStatus.PENDING,
            )
            .values(status=ApprovalStatus.EXPIRED)
        )
        await expire_db.commit()
    return ApprovalStatus.EXPIRED
