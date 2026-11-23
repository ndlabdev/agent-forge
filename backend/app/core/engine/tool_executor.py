"""Running the tool calls of one step: a person's approval where one is needed
(the run pauses, or waits inline), guardrails on what comes back, and what is
recorded of each call.

Calls the model asks for in one turn run at the same time when they can
(at most TOOL_CALL_CONCURRENCY): consecutive calls of tools marked
`parallel_safe` form a group. Anything else runs alone, in order, as before —
a call that needs approval (so a pause still finds every call before it
done), a tool holding a live session (the browser), one that asks for
approval per call, and, when guardrails can lock acting tools after an
injection, any tool such a lock could apply to (in order, an earlier call's
result could have locked it). A group's results are checked, recorded and
given back in the calls' order, whatever order they finish in.
"""
import asyncio
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from app.config import get_settings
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

        idx = start
        while idx < len(step.calls):
            decision = decision_for_start if idx == start else None
            group = self._group(step.calls, idx, approval_tools) if decision is None else 1
            if group > 1:
                await self._run_group(step, idx, group)
                idx += group
                continue
            await self._run_one(step, idx, decision, approval_tools, approval_timeout)
            idx += 1

    def _parallel_ok(self, tc: ToolCall, approval_tools: set[str]) -> bool:
        ctx = self._ctx
        tool = ctx.toolset.tool_map.get(tc.name)
        return (
            tool is not None
            and getattr(tool, "parallel_safe", False)
            and tc.name not in approval_tools
            and not getattr(tool, "live_session", False)
            and getattr(tool, "approval_reason", None) is None
            and (ctx.guard is None or not (ctx.guard.may_lock(tc.name) or ctx.guard.off_topic))
        )

    def _group(self, calls: list[ToolCall], idx: int, approval_tools: set[str]) -> int:
        """How many calls from calls[idx] run together (1: this one alone)."""
        if get_settings().TOOL_CALL_CONCURRENCY <= 1:
            return 1
        n = 0
        while idx + n < len(calls) and self._parallel_ok(calls[idx + n], approval_tools):
            n += 1
        return max(n, 1)

    async def _run_group(self, step: ToolStep, start: int, n: int) -> None:
        """step.calls[start:start + n] at the same time (all parallel_safe, none
        needing a person), then their results in order."""
        ctx = self._ctx
        calls = step.calls[start:start + n]
        inputs = []
        for tc in calls:
            await ctx.emit("tool_call", {"step": step.num, "tool": tc.name})
            if ctx.toolset.person_memory is not None:
                ctx.toolset.person_memory.saw(tc.name)
            inputs.append(ctx.guard.tool_input(tc.input) if ctx.guard is not None else tc.input)
        logger.debug("tool_calls_parallel run=%s step=%d tools=%s", ctx.run.id, step.num, [c.name for c in calls])
        limit = asyncio.Semaphore(get_settings().TOOL_CALL_CONCURRENCY)

        async def one(tc: ToolCall, real_input: dict) -> tuple[Any, float, int]:
            async with limit:
                started = time.time()
                t0 = time.perf_counter()
                result = await ctx.toolset.tool_map[tc.name].execute(**real_input)
                took = round((time.perf_counter() - t0) * 1000)
            await ctx.emit("tool_result", {"step": step.num, "tool": tc.name, "ok": not result.is_error})
            return result, started, took

        done = await asyncio.gather(*(one(tc, i) for tc, i in zip(calls, inputs)))
        verdicts = await asyncio.gather(*(
            _second_look(ctx.guard, tc.name, result.content, result.is_error) if ctx.guard is not None
            else _no_look() for tc, (result, _s, _t) in zip(calls, done)))
        group_id = f"{step.num}.{start}"
        for tc, (result, started, took), verdict in zip(calls, done, verdicts):
            tool = ctx.toolset.tool_map[tc.name]
            await self._take_outputs(result.metadata, result.is_error)
            content, guard_action = result.content, None
            if ctx.guard is not None:
                content, guard_action = ctx.guard.tool_result(tc.name, content, step.num, result.is_error, verdict)
            record = await self._record(tc, tool, result, content, result.is_error, guard_action, started, took)
            record["parallel_group"] = group_id
            step.record["tool_calls"].append(record)
            step.results.append(self._result_entry(tc, result, content, result.is_error, guard_action))

    async def _run_one(
        self, step: ToolStep, idx: int, decision: str | None, approval_tools: set[str], approval_timeout: int,
    ) -> None:
        """One call alone: approval when needed, then the tool."""
        ctx = self._ctx
        tc = step.calls[idx]
        if decision is None:
            # On resume this event was already emitted before the pause.
            await ctx.emit("tool_call", {"step": step.num, "tool": tc.name})
            logger.debug("tool_call run=%s step=%d tool=%s", ctx.run.id, step.num, tc.name)

        tool = ctx.toolset.tool_map.get(tc.name)
        if ctx.toolset.person_memory is not None:
            ctx.toolset.person_memory.saw(tc.name)  # outside content from here on: nothing more is remembered
        guard = ctx.guard
        real_input = guard.tool_input(tc.input) if guard is not None else tc.input
        # Where it sends to must be on the agent's allowed lists — checked
        # before anyone is asked: a person can't approve what isn't allowed.
        refused = (guard.check_off_topic(tc.name) or guard.check_destination(tc.name, real_input)
                   or guard.check_tool_leak(tc.name, real_input)) if guard is not None and tool is not None else None
        # A tool may ask for approval of one particular call (the browser:
        # buying, deleting, submitting a password…), whatever the agent's settings.
        live_reason: str | None = None
        if (tool is not None and refused is None and decision is None and not ctx.dry_run_tools
                and tc.name not in approval_tools):
            live_reason = await self._live_reason(tool, tc.name, real_input, step.num)

        result = None
        result_content: str = ""
        is_error = False
        if tool is None:
            run_it, result_content, is_error = False, f"Unknown tool: {tc.name}", True
        elif refused is not None:
            run_it, result_content, is_error = False, refused, True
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
            verdict = await _second_look(guard, tc.name, result_content, is_error)
            result_content, guard_action = guard.tool_result(tc.name, result_content, step.num, is_error, verdict)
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
        guard_action: str | None, tool_started: float, duration_ms: int | None = None,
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
            "duration_ms": duration_ms if duration_ms is not None else round((time.time() - tool_started) * 1000),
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
        guard = self._ctx.guard
        result_entry: dict[str, Any] = {
            "id": tc.id,
            # Outside content goes to the model marked as data (stored as it came).
            "result": guard.mark(tc.name, result_content) if guard is not None and not is_error else result_content,
            "is_error": is_error,
        }
        # Retrieved passages travel with the result so adapters that
        # support it (Claude search_result blocks) get native citations.
        search_results = result.metadata.get("search_results") if result is not None and not is_error else None
        if search_results and guard is not None:
            # A blocked result is withheld entirely; hidden PII stays hidden in passages too.
            search_results = None if guard_action == "blocked" else guard.search_results(search_results)
        if search_results:
            result_entry["search_results"] = search_results
        return result_entry


async def _second_look(guard: Any, tool_name: str, content: str, is_error: bool) -> bool | None:
    """A small model's verdict on outside content the patterns didn't flag
    (guardrails detector "model"), else None."""
    from app.core import guardrails
    if not guard.wants_model_scan(tool_name, is_error) or guardrails.scan_injection(content):
        return None
    return await guardrails.model_scan(content)


async def _no_look() -> None:
    return None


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
