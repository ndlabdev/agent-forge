"""Running the tool calls of one step: a person's approval where one is needed
(the run pauses, or waits inline), guardrails on what comes back, and what is
recorded of each call."""
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from app.core.engine import approval
from app.core.engine.limits import MAX_INLINE_APPROVAL_WAIT_SECONDS
from app.core.engine.redaction import _sanitize_tool_input, _shown_input
from app.core.engine.state import RunContext, RunState
from app.core.providers.base import ToolCall
from app.core.run_state import EngineSuspended, SnapshotError
from app.models.approval_request import ApprovalStatus
from app.tools.base import Tool

logger = logging.getLogger(__name__)

WaitForApproval = Callable[..., Awaitable[str]]


@dataclass(slots=True)
class ToolStep:
    """One step's tool calls as they're run (what a pause saves of the step)."""
    num: int
    record: dict[str, Any]
    calls: list[ToolCall]
    results: list[dict[str, Any]]
    # The model's message that asked for the calls (formatted up front, so a pause can save it).
    assistant_message: dict


class ToolExecutor:
    def __init__(self, ctx: RunContext, state: RunState, wait_for_approval: WaitForApproval) -> None:
        self._ctx = ctx
        self._state = state
        self._wait_for_approval = wait_for_approval

    async def execute(self, step: ToolStep, start: int = 0, decision_for_start: str | None = None) -> None:
        """Run step.calls[start:], appending to step.results / step.record.

        decision_for_start: the approval outcome for calls[start] when
        resuming. Raises EngineSuspended when a call needs approval and the
        run may suspend.
        """
        ctx = self._ctx
        approval_tools, approval_timeout = approval.approval_settings(ctx.agent, ctx.dry_run_tools)

        for idx in range(start, len(step.calls)):
            tc = step.calls[idx]
            decision = decision_for_start if idx == start else None
            if decision is None:
                # On resume this event was already emitted before the pause.
                await ctx.emit("tool_call", {"step": step.num, "tool": tc.name})
                logger.debug("tool_call run=%s step=%d tool=%s", ctx.run.id, step.num, tc.name)

            tool = ctx.toolset.tool_map.get(tc.name)
            if ctx.toolset.person_memory is not None:
                ctx.toolset.person_memory.saw(tc.name)  # outside content from here on: nothing more is remembered
            guard = ctx.guard
            real_input = guard.tool_input(tc.input) if guard is not None else tc.input
            # A tool may ask for approval of one particular call (the browser:
            # buying, deleting, submitting a password…), whatever the agent's settings.
            live_reason: str | None = None
            if tool is not None and decision is None and not ctx.dry_run_tools and tc.name not in approval_tools:
                live_reason = await self._live_reason(tool, tc.name, real_input, step.num)

            result = None
            result_content: str = ""
            is_error = False
            if tool is None:
                run_it, result_content, is_error = False, f"Unknown tool: {tc.name}", True
            elif decision is not None or tc.name in approval_tools or live_reason:
                # ── Human-in-the-Loop ──
                if decision is None:
                    decision = await self._ask(step, idx, tool, live_reason, approval_timeout)
                run_it, result_content, is_error = _approval_outcome(decision, tc.name, live_reason)
            else:
                run_it = True

            tool_started = time.time()
            if run_it:
                result = await tool.execute(**real_input)
                result_content = result.content
                is_error = result.is_error
                await self._take_outputs(result.metadata, is_error)

            guard_action = None
            if guard is not None and run_it:
                result_content, guard_action = guard.tool_result(tc.name, result_content, step.num, is_error)
            await ctx.emit("tool_result", {"step": step.num, "tool": tc.name, "ok": not is_error})

            step.record["tool_calls"].append(await self._record(
                tc, tool, result, result_content, is_error, guard_action, tool_started))
            step.results.append(self._result_entry(tc, result, result_content, is_error, guard_action))

    async def _live_reason(self, tool: Tool, name: str, real_input: dict, step_num: int) -> str | None:
        """Why this one call needs a person, if it does: the tool says so, or
        guardrails do after a likely prompt injection (acting tools then need a human)."""
        live_reason: str | None = None
        check = getattr(tool, "approval_reason", None)
        if check is not None:
            try:
                live_reason = await check(**real_input)
            except Exception:
                live_reason = None
        if live_reason is None and self._ctx.guard is not None:
            live_reason = self._ctx.guard.lock_reason(name, step_num)
        return live_reason

    async def _ask(self, step: ToolStep, idx: int, tool: Tool, live_reason: str | None, approval_timeout: int) -> str:
        """Ask a person about step.calls[idx]: pause the run (raises
        EngineSuspended) or, when it can't pause, wait inline for the decision."""
        ctx, state = self._ctx, self._state
        tc = step.calls[idx]
        # A tool holding a live session (an open browser page) is
        # approved inline: suspending would lose the page.
        if state.can_suspend and not getattr(tool, "live_session", False):
            approval_id = str(uuid.uuid4())
            try:
                saved = approval.snapshot(ctx, state, step, idx, approval_id)
            except SnapshotError as exc:
                state.can_suspend = False
                logger.warning(
                    "suspend_unavailable run=%s err=%s — waiting inline", ctx.run.id, exc,
                )
            else:
                raise EngineSuspended(saved, {
                    "id": approval_id,
                    "step": step.num,
                    "tool_name": tc.name,
                    # With the reason a tool or a guardrail asked for it ("why").
                    "tool_input": _sanitize_tool_input(_shown_input(tool, tc.input, live_reason)),
                    "timeout_seconds": approval_timeout,
                })
        return await self._wait_for_approval(
            run=ctx.run, agent=ctx.agent, db=ctx.db,
            step=step.num, tool_name=tc.name,
            tool_input=_shown_input(tool, tc.input, live_reason),
            timeout=min(approval_timeout, MAX_INLINE_APPROVAL_WAIT_SECONDS),
            emit_fn=ctx.emit,
        )

    async def _take_outputs(self, metadata: dict, is_error: bool) -> None:
        """What a call made beyond its text: files, a cost, an artifact."""
        state = self._state
        # Collect generated file attachments (one, or several
        # for image_generate variations)
        if not is_error:
            att = metadata.get("attachment")
            if att:
                state.generated_attachments.append(att)
            state.generated_attachments.extend(metadata.get("attachments") or [])
        # Paid tool calls (image generation) count toward the run's
        # cost and the agent's budget, checked after the next LLM call.
        tool_cost = float(metadata.get("cost") or 0)
        state.total_cost += tool_cost
        if not is_error and metadata.get("artifact"):
            await self._ctx.emit("artifact", metadata["artifact"])

    async def _record(
        self, tc: ToolCall, tool: Tool | None, result: Any, result_content: str, is_error: bool,
        guard_action: str | None, tool_started: float,
    ) -> dict[str, Any]:
        """The call as stored on the step."""
        tool_record: dict[str, Any] = {
            "id": tc.id,
            "name": tc.name,
            "input": _sanitize_tool_input(_shown_input(tool, tc.input)),
            "result": result_content,
            "is_error": is_error,
            # Timing for traces (core/tracing.py): when the call ran, how long.
            "started_at": round(tool_started * 1000),
            "duration_ms": round((time.time() - tool_started) * 1000),
        }
        if guard_action:
            tool_record["guardrail"] = {"check": "injection", "action": guard_action}
        if self._ctx.run.debug_mode:
            tool_record["full_result"] = result_content
        if result is not None and result.metadata.get("browser"):
            tool_record["browser"] = result.metadata["browser"]
            await self._ctx.emit("browser", result.metadata["browser"])
        if result is not None and result.metadata.get("image_generation"):
            tool_record["image_generation"] = result.metadata["image_generation"]
        # Knowledge searches keep their retrieval trace (query, scores,
        # source ids) — small, and what retrieval evals score against.
        if result is not None and result.metadata.get("retrieval"):
            tool_record["retrieval"] = result.metadata["retrieval"]
        return tool_record

    def _result_entry(
        self, tc: ToolCall, result: Any, result_content: str, is_error: bool, guard_action: str | None,
    ) -> dict[str, Any]:
        """The call's result as given back to the model."""
        result_entry: dict[str, Any] = {
            "id": tc.id,
            "result": result_content,
            "is_error": is_error,
        }
        # Retrieved passages travel with the result so adapters that
        # support it (Claude search_result blocks) get native citations.
        search_results = result.metadata.get("search_results") if result is not None and not is_error else None
        guard = self._ctx.guard
        if search_results and guard is not None:
            # A blocked result is withheld entirely; hidden PII stays hidden in passages too.
            search_results = None if guard_action == "blocked" else guard.search_results(search_results)
        if search_results:
            result_entry["search_results"] = search_results
        return result_entry


def _approval_outcome(decision: str, tool_name: str, live_reason: str | None) -> tuple[bool, str, bool]:
    """(run it, else the result the model is given, is that an error)."""
    if decision == ApprovalStatus.APPROVED:
        return True, "", False
    if decision == ApprovalStatus.EXPIRED:
        return False, f"Tool '{tool_name}' was not run: the approval request expired.", True
    if live_reason:
        # Say what was refused, so the model doesn't ask again.
        return False, (f"The user rejected this action ({live_reason}) It was not done. "
                       "Don't try it again — tell the user what you did and what's left for them."), True
    return False, f"Tool '{tool_name}' was rejected by user.", True
