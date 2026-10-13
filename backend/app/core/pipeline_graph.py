"""The steps of a multi-step agent as a LangGraph state graph.

One node per step, run from the top down. A node ends by naming where to go:
the step below it, the end, or — for an approval that was rejected — the step
the rejection sends the run back to. A step whose "when" doesn't hold is
skipped. Steps name each other by id (core/pipeline_refs.py). Compiled with a
checkpointer, the graph saves its state after every step, so a run whose
worker died continues at the step it was on (workers/pipeline_runner.py).

Nothing here touches the database or Redis: running an agent, publishing
events and reading the clock come in through `Deps`. A node may run more than
once — LangGraph re-runs the node that was interrupted — so `run_child` must
return the same child run for the same `ChildSpec`.
"""

from __future__ import annotations

import asyncio
import operator
import os
from dataclasses import dataclass, field
from typing import Annotated, Any, Awaitable, Callable, TypedDict

from app.config import get_settings
from app.core import pipeline_refs

# LangGraph reports to LangSmith through its own SDK when tracing is on in the
# environment: the whole run state, without the content opt-in of trace
# destinations (core/tracing.py). The SDK caches what it reads from the
# environment, so the cache is dropped too (something may have imported it first).
if not get_settings().LANGGRAPH_LANGSMITH_TRACING:
    for _variable in ("LANGSMITH_TRACING_V2", "LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", "LANGCHAIN_TRACING"):
        os.environ[_variable] = "false"
    from langsmith import utils as _langsmith_utils
    _langsmith_utils.get_env_var.cache_clear()

from langgraph.graph import END, START, StateGraph  # noqa: E402
from langgraph.types import Command, interrupt  # noqa: E402

from app.models.run import RunStatus  # noqa: E402

MAX_EXECUTIONS = 50
# How often one step may run in a run. A step repeats when an approval is
# rejected with "redo from step N" — and every repeat of an agent step is paid for.
MAX_STEP_REPEATS = 5
# How much of a step's result goes into a later step's task. The result itself
# is kept whole (it may be the run's answer); a later step pays for every
# character it is given, on every one of its model calls.
MAX_RESULT_CHARS_IN_TASK = 24_000
# What a redone step is shown of its earlier answer and of the reviewer's note.
MAX_PREVIOUS_ATTEMPT_CHARS = 8_000
MAX_NOTE_CHARS = 1_000
# Running time a multi-step run may use (time spent waiting for an approval excluded).
WALL_BUDGET_MS = 2_100_000  # 35 min


def _merge(left: dict, right: dict) -> dict:
    return {**left, **right}


class PipelineState(TypedDict, total=False):
    input: str
    results: Annotated[dict[str, str], _merge]  # str(step_number) → result
    # What the steps left besides their text: an agent step's structured
    # output, a parallel step's results one by one.
    outputs: Annotated[dict[str, dict], _merge]
    branches: Annotated[dict[str, list[str]], _merge]
    # Steps that have no result to give: their condition wasn't met, or they
    # failed and the run went on. (False again once the step runs.)
    skipped: Annotated[dict[str, bool], _merge]
    credits: Annotated[int, operator.add]
    cost: Annotated[float, operator.add]
    executions: Annotated[int, operator.add]  # steps run so far
    visits: Annotated[dict[str, int], _merge]  # str(step_number) → times it has run
    active_ms: Annotated[int, operator.add]
    last_step: int  # the last agent / parallel step that ran
    failure: dict[str, str] | None  # {"status": "error" | "timeout", "message": …}
    # After a rejection: what the reviewer said, for the step that is redone.
    feedback: dict | None  # {"step": number, "note": str}


@dataclass(frozen=True)
class ChildSpec:
    """One agent run made by a step. (step, execution, branch) identifies it:
    the same spec is the same run, however often the node runs."""
    step: int
    execution: int
    branch: int
    agent_id: str
    task: str
    research: dict | None = None


@dataclass(frozen=True)
class ChildResult:
    status: str
    result: str | None
    error_message: str | None
    credits: int
    cost: float
    output: dict | None = None  # the run's structured output, if its agent has a schema


@dataclass(frozen=True)
class Deps:
    run_child: Callable[[ChildSpec], Awaitable[ChildResult]]
    emit: Callable[[str, dict], Awaitable[None]]
    set_current_step: Callable[[int], Awaitable[None]]
    now_ms: Callable[[], int]
    # Names of the steps' agents, for labelling the results of a parallel step.
    agent_names: dict[str, str] = field(default_factory=dict)


def initial_state(steps: list[dict], task: str) -> PipelineState:
    return {"input": task, "results": {}, "outputs": {}, "branches": {}, "skipped": {}, "credits": 0, "cost": 0.0,
            "executions": 0, "visits": {}, "active_ms": 0, "last_step": steps[0]["step_number"], "failure": None,
            "feedback": None}


def node_name(step_number: int) -> str:
    return f"step_{step_number}"


def _failure(status: str, message: str) -> dict[str, str]:
    return {"status": status, "message": message}


def _context(steps: list[dict], step: dict, state: PipelineState, *, clip: bool) -> pipeline_refs.Context:
    """What *step* can read: the results above it, in this run."""
    number = step["step_number"]
    results = {int(k): v for k, v in (state.get("results") or {}).items()}
    skipped = state.get("skipped") or {}
    # "Previous": the nearest step above that did work and has something to show.
    previous = ""
    for earlier in reversed([s for s in steps if s["step_number"] < number]):
        n = earlier["step_number"]
        if earlier.get("step_type", "agent") != "approval" and str(n) in (state.get("results") or {}) \
                and not skipped.get(str(n)):
            previous = results[n]
            break
    return pipeline_refs.Context(
        input=state.get("input", ""),
        number_of_id={s["id"]: s["step_number"] for s in steps if s.get("id")},
        results=results,
        outputs={int(k): v for k, v in (state.get("outputs") or {}).items()},
        branches={int(k): v for k, v in (state.get("branches") or {}).items()},
        previous=previous,
        clip=MAX_RESULT_CHARS_IN_TASK if clip else None,
    )


def _with_feedback(task: str, step: dict, state: PipelineState) -> str:
    """A step that is redone after a rejection is told what it wrote and what
    the reviewer said — without anyone having to ask for it in the task."""
    feedback = state.get("feedback") or {}
    if feedback.get("step") != step["step_number"]:
        return task
    before = (state.get("results") or {}).get(str(step["step_number"]), "")
    parts = [task, "This is a second attempt: your earlier answer was not approved."]
    if before:
        parts.append("Your earlier answer:\n" + before[:MAX_PREVIOUS_ATTEMPT_CHARS])
    if feedback.get("note"):
        parts.append("The reviewer's note:\n" + str(feedback["note"])[:MAX_NOTE_CHARS])
    return "\n\n".join(parts)


async def _agent(steps: list[dict], step: dict, state: PipelineState, deps: Deps, following: str) -> tuple[dict, str]:
    number = step["step_number"]
    task = pipeline_refs.resolve(step["task_template"], _context(steps, step, state, clip=True))
    task = _with_feedback(task, step, state)
    await deps.emit("step_start", {"step": number, "agent_id": step["agent_id"], "task": task[:200]})
    child = await deps.run_child(ChildSpec(
        step=number, execution=state.get("executions", 0), branch=0,
        agent_id=step["agent_id"], task=task, research=step.get("research"),
    ))
    await deps.emit("step_done", {
        "step": number, "status": child.status, "result": (child.result or child.error_message or "")[:500],
    })
    update: dict[str, Any] = {"credits": child.credits, "cost": child.cost, "last_step": number, "feedback": None}
    if child.status == RunStatus.SUCCESS:
        update["results"] = {str(number): child.result or ""}
        update["outputs"] = {str(number): child.output or {}}
        update["skipped"] = {str(number): False}
    elif step.get("on_error", "stop") == "stop":
        update["failure"] = _failure(
            RunStatus.ERROR, f"Step {number} failed: {child.error_message or child.status}")
        return update, END
    else:
        # The run goes on without it: it has no result, and says so to what reads it.
        update["results"] = {str(number): ""}
        update["outputs"] = {str(number): {}}
        update["skipped"] = {str(number): True}
    return update, following


def _labels(branches: list[dict], names: dict[str, str]) -> list[str]:
    """What each agent of a parallel step is called in its joined result."""
    labels = [names.get(b["agent_id"]) or f"Agent {i + 1}" for i, b in enumerate(branches)]
    return [f"{label} ({i + 1})" if labels.count(label) > 1 else label for i, label in enumerate(labels)]


async def _parallel(steps: list[dict], step: dict, state: PipelineState, deps: Deps, following: str) -> tuple[dict, str]:
    number = step["step_number"]
    branches = step.get("branches") or []
    await deps.emit("step_start", {"step": number, "parallel": True, "branches": len(branches)})

    ctx = _context(steps, step, state, clip=True)
    # Wait for every branch even when one raises: a branch left running behind
    # a retry would be executed twice.
    outcomes = await asyncio.gather(
        *[
            deps.run_child(ChildSpec(
                step=number, execution=state.get("executions", 0), branch=i, agent_id=b["agent_id"],
                task=_with_feedback(pipeline_refs.resolve(b["task_template"], ctx), step, state),
            ))
            for i, b in enumerate(branches)
        ],
        return_exceptions=True,
    )
    for outcome in outcomes:
        if isinstance(outcome, BaseException):
            raise outcome

    labels = _labels(branches, deps.agent_names)
    each: list[str] = []
    parts: list[str] = []
    failed: list[str] = []
    credits, cost = 0, 0.0
    for label, child in zip(labels, outcomes):
        credits += child.credits
        cost += child.cost
        if child.status == RunStatus.SUCCESS:
            each.append(child.result or "")
            parts.append(f"{label}:\n{child.result or ''}")
        else:
            # What went wrong is for the run's page — never for a later step's prompt.
            each.append("")
            failed.append(label)
    joined = "\n\n".join(parts)

    await deps.emit("step_done", {
        "step": number, "status": "error" if failed else "success", "result": joined[:500],
    })
    update: dict[str, Any] = {"credits": credits, "cost": cost, "last_step": number, "feedback": None,
                              "results": {str(number): joined}, "branches": {str(number): each},
                              "skipped": {str(number): not parts}}
    if failed and step.get("on_error", "stop") == "stop":
        update["failure"] = _failure(RunStatus.ERROR, f"Step {number}: {', '.join(failed)} failed")
        return update, END
    return update, following


async def _approval(steps: list[dict], step: dict, state: PipelineState, deps: Deps, following: str) -> tuple[dict, str]:
    """Wait for a person. `interrupt` ends this run of the graph with the
    request; the node runs again from its first line once there is a decision
    (approved / rejected / expired) — so nothing before it may have an effect."""
    number = step["step_number"]
    spec = step.get("approval") or {}
    ctx = _context(steps, step, state, clip=True)
    question = pipeline_refs.resolve(spec.get("message_template") or "", ctx).strip()
    # With no question of its own, the person is shown what there is to approve.
    answer = interrupt({
        "step": number,
        "execution": state.get("executions", 0),
        "message": question or ctx.previous,
        "timeout_seconds": spec.get("timeout_seconds", 3600),
    })
    # (A run paused before decisions carried a note resumes with the bare decision.)
    decision, note = (answer.get("decision"), answer.get("note")) if isinstance(answer, dict) else (answer, None)
    await deps.emit("step_done", {"step": number, "status": decision, "result": f"Approval {decision}"})
    update: dict[str, Any] = {"results": {str(number): decision}, "skipped": {str(number): False}}
    if decision == "approved":
        return update, following
    # Only a person's "no" goes back. A request nobody answered ends the run:
    # going back would redo the work and ask again, unattended.
    back = _back_to(steps, spec)
    if decision == "rejected" and back is not None:
        update["feedback"] = {"step": back, "note": (note or "").strip()}
        return update, node_name(back)
    update["failure"] = _failure(RunStatus.ERROR, f"Step {number} was not approved ({decision})")
    return update, END


def _back_to(steps: list[dict], spec: dict) -> int | None:
    """The number of the step a rejection goes back to, if any."""
    if spec.get("on_reject"):
        return next((s["step_number"] for s in steps if s.get("id") == spec["on_reject"]), None)
    return spec.get("on_reject_step")  # steps saved before steps had ids


_STEP_TYPES = {"agent": _agent, "parallel": _parallel, "approval": _approval}


def _destinations(steps: list[dict], step: dict, following: str) -> tuple[str, ...]:
    back = _back_to(steps, step.get("approval") or {}) if step.get("step_type") == "approval" else None
    if back is not None:
        return tuple({following, node_name(back), END})
    return tuple({following, END})


def _when_holds(steps: list[dict], step: dict, state: PipelineState) -> bool:
    when = step.get("when")
    if not when:
        return True
    ref = pipeline_refs.parse(when["source"])
    if ref is None:
        return False
    actual = pipeline_refs.value_of(ref, _context(steps, step, state, clip=False))
    return pipeline_refs.evaluate(when["operator"], actual, when.get("value", ""))


def _node(steps: list[dict], index: int, deps: Deps) -> Callable[[PipelineState], Awaitable[Command]]:
    step = steps[index]
    run_step = _STEP_TYPES[step.get("step_type", "agent")]
    following = node_name(steps[index + 1]["step_number"]) if index + 1 < len(steps) else END

    async def node(state: PipelineState) -> Command:
        if state.get("executions", 0) >= MAX_EXECUTIONS:
            return Command(goto=END, update={"failure": _failure(
                RunStatus.ERROR,
                f"The run exceeded {MAX_EXECUTIONS} step executions (a loop that never ends?)",
            )})
        if state.get("active_ms", 0) > WALL_BUDGET_MS:
            return Command(goto=END, update={"failure": _failure(
                RunStatus.TIMEOUT, "The run exceeded the time its steps may take")})
        number = step["step_number"]
        visits = (state.get("visits") or {}).get(str(number), 0)
        if visits >= MAX_STEP_REPEATS:
            return Command(goto=END, update={"failure": _failure(
                RunStatus.ERROR,
                f"Step {number} already ran {MAX_STEP_REPEATS} times in this run, so the run was stopped "
                "(it kept being sent back)",
            )})

        # "Only run this step when…": otherwise the run simply goes on below it.
        if not _when_holds(steps, step, state):
            await deps.emit("step_done", {"step": number, "status": "skipped", "result": "Condition not met"})
            return Command(goto=following, update={
                "results": {str(number): ""}, "outputs": {str(number): {}}, "branches": {str(number): []},
                "skipped": {str(number): True}, "executions": 1,
            })

        started = deps.now_ms()
        await deps.set_current_step(number)
        update, goto = await run_step(steps, step, state, deps, following)
        update["executions"] = 1
        update["visits"] = {str(number): visits + 1}
        update["active_ms"] = deps.now_ms() - started
        return Command(goto=goto, update=update)

    return node


def build(steps: list[dict], deps: Deps) -> StateGraph:
    """The graph of *steps* (as stored on an agent), not yet compiled."""
    graph = StateGraph(PipelineState)
    for index, step in enumerate(steps):
        following = node_name(steps[index + 1]["step_number"]) if index + 1 < len(steps) else END
        graph.add_node(node_name(step["step_number"]), _node(steps, index, deps),
                       destinations=_destinations(steps, step, following))
    graph.add_edge(START, node_name(steps[0]["step_number"]))
    return graph
