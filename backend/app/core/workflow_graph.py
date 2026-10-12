"""A workflow's steps as a LangGraph state graph.

One node per step. The steps stay the list the API stores — a node ends by
naming where to go: the following step, a condition's `then_step` /
`else_step` or an approval's `on_reject_step` (a jump, forwards or back), or
the end. Compiled with a
checkpointer, the graph saves its state after every step, so a workflow whose
worker died continues at the step it was on (workers/workflow_runner.py).

Nothing here touches the database or Redis: running an agent, publishing
events and reading the clock come in through `Deps`. A node may run more than
once — LangGraph re-runs the node that was interrupted — so `run_child` must
return the same child run for the same `ChildSpec`.
"""

from __future__ import annotations

import asyncio
import operator
import os
from dataclasses import dataclass
from typing import Annotated, Any, Awaitable, Callable, TypedDict

from app.config import get_settings

# LangGraph reports to LangSmith through its own SDK when tracing is on in the
# environment: the whole workflow state, without the content opt-in of trace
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
# Running time a workflow may use (time spent waiting between tasks excluded).
WALL_BUDGET_MS = 2_100_000  # 35 min


def _merge(left: dict, right: dict) -> dict:
    return {**left, **right}


class WorkflowState(TypedDict, total=False):
    input: str
    results: Annotated[dict[str, str], _merge]  # str(step_number) → result
    credits: Annotated[int, operator.add]
    cost: Annotated[float, operator.add]
    executions: Annotated[int, operator.add]  # steps run so far, conditions included
    active_ms: Annotated[int, operator.add]
    last_step: int  # the last agent / parallel step that ran
    failure: dict[str, str] | None  # {"status": "error" | "timeout", "message": …}


@dataclass(frozen=True)
class ChildSpec:
    """One agent run of a workflow. (step, execution, branch) identifies it:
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


@dataclass(frozen=True)
class Deps:
    run_child: Callable[[ChildSpec], Awaitable[ChildResult]]
    emit: Callable[[str, dict], Awaitable[None]]
    set_current_step: Callable[[int], Awaitable[None]]
    resolve: Callable[[str, str, dict[int, str]], str]  # template, input, step results
    evaluate: Callable[[str, str, str], bool]  # source, operator, value
    now_ms: Callable[[], int]


def initial_state(steps: list[dict], workflow_input: str) -> WorkflowState:
    return {"input": workflow_input, "results": {}, "credits": 0, "cost": 0.0, "executions": 0,
            "active_ms": 0, "last_step": steps[0]["step_number"], "failure": None}


def node_name(step_number: int) -> str:
    return f"step_{step_number}"


def _results(state: WorkflowState) -> dict[int, str]:
    return {int(k): v for k, v in state.get("results", {}).items()}


def _failure(status: str, message: str) -> dict[str, str]:
    return {"status": status, "message": message}


async def _agent(step: dict, state: WorkflowState, deps: Deps, following: str) -> tuple[dict, str]:
    number = step["step_number"]
    task = deps.resolve(step["task_template"], state["input"], _results(state))
    await deps.emit("step_start", {"step": number, "agent_id": step["agent_id"], "task": task[:200]})
    child = await deps.run_child(ChildSpec(
        step=number, execution=state.get("executions", 0), branch=0,
        agent_id=step["agent_id"], task=task, research=step.get("research"),
    ))
    await deps.emit("step_done", {
        "step": number, "status": child.status, "result": (child.result or child.error_message or "")[:500],
    })
    update: dict[str, Any] = {"credits": child.credits, "cost": child.cost, "last_step": number}
    if child.status == RunStatus.SUCCESS:
        update["results"] = {str(number): child.result or ""}
    elif step.get("on_error", "stop") == "stop":
        update["failure"] = _failure(
            RunStatus.ERROR, f"Step {number} failed: {child.error_message or child.status}")
        return update, END
    else:
        update["results"] = {str(number): ""}
    return update, following


async def _condition(step: dict, state: WorkflowState, deps: Deps, following: str) -> tuple[dict, str]:
    cond = step["condition"]
    source = deps.resolve(cond["source"], state["input"], _results(state))
    matched = deps.evaluate(source, cond["operator"], cond.get("value", ""))
    target = cond["then_step"] if matched else cond["else_step"]
    await deps.emit("step_done", {
        "step": step["step_number"], "status": "condition",
        "result": f"Condition {'matched' if matched else 'not matched'} → Step {target}",
    })
    return {}, node_name(target)


async def _parallel(step: dict, state: WorkflowState, deps: Deps, following: str) -> tuple[dict, str]:
    number = step["step_number"]
    branches = step.get("branches") or []
    await deps.emit("step_start", {"step": number, "parallel": True, "branches": len(branches)})

    results = _results(state)
    # Wait for every branch even when one raises: a branch left running behind
    # a retry would be executed twice.
    outcomes = await asyncio.gather(
        *[
            deps.run_child(ChildSpec(
                step=number, execution=state.get("executions", 0), branch=i, agent_id=b["agent_id"],
                task=deps.resolve(b["task_template"], state["input"], results),
            ))
            for i, b in enumerate(branches)
        ],
        return_exceptions=True,
    )
    for outcome in outcomes:
        if isinstance(outcome, BaseException):
            raise outcome

    texts: list[str] = []
    any_failed = False
    credits, cost = 0, 0.0
    for i, child in enumerate(outcomes):
        credits += child.credits
        cost += child.cost
        if child.status == RunStatus.SUCCESS:
            texts.append(f"[Branch {i + 1}] {child.result or ''}")
        else:
            any_failed = True
            texts.append(f"[Branch {i + 1}] (failed: {child.error_message or child.status})")
    joined = "\n\n".join(texts)

    await deps.emit("step_done", {
        "step": number, "status": "error" if any_failed else "success", "result": joined[:500],
    })
    update: dict[str, Any] = {"credits": credits, "cost": cost, "last_step": number,
                              "results": {str(number): joined}}
    if any_failed and step.get("on_error", "stop") == "stop":
        update["failure"] = _failure(RunStatus.ERROR, f"Step {number} (parallel) had a failed branch")
        return update, END
    return update, following


async def _approval(step: dict, state: WorkflowState, deps: Deps, following: str) -> tuple[dict, str]:
    """Wait for a person. `interrupt` ends this run of the graph with the
    request; the node runs again from its first line once there is a decision
    (approved / rejected / expired) — so nothing before it may have an effect."""
    number = step["step_number"]
    spec = step["approval"]
    decision = interrupt({
        "step": number,
        "execution": state.get("executions", 0),
        "message": deps.resolve(spec["message_template"], state["input"], _results(state)),
        "timeout_seconds": spec.get("timeout_seconds", 3600),
    })
    await deps.emit("step_done", {"step": number, "status": decision, "result": f"Approval {decision}"})
    update: dict[str, Any] = {"results": {str(number): decision}}
    if decision == "approved":
        return update, following
    # Only a person's "no" takes the rejection path. A request nobody answered
    # ends the workflow: looping back would redo the work and ask again, unattended.
    if decision == "rejected" and spec.get("on_reject_step") is not None:
        return update, node_name(spec["on_reject_step"])
    update["failure"] = _failure(RunStatus.ERROR, f"Step {number} was not approved ({decision})")
    return update, END


_STEP_TYPES = {"agent": _agent, "condition": _condition, "parallel": _parallel, "approval": _approval}


def _destinations(step: dict, following: str) -> tuple[str, ...]:
    if step.get("step_type") == "condition":
        cond = step["condition"]
        return tuple({node_name(cond["then_step"]), node_name(cond["else_step"]), END})
    if step.get("step_type") == "approval" and step["approval"].get("on_reject_step") is not None:
        return tuple({following, node_name(step["approval"]["on_reject_step"]), END})
    return tuple({following, END})


def _node(steps: list[dict], index: int, deps: Deps) -> Callable[[WorkflowState], Awaitable[Command]]:
    step = steps[index]
    run_step = _STEP_TYPES[step.get("step_type", "agent")]
    following = node_name(steps[index + 1]["step_number"]) if index + 1 < len(steps) else END

    async def node(state: WorkflowState) -> Command:
        if state.get("executions", 0) >= MAX_EXECUTIONS:
            return Command(goto=END, update={"failure": _failure(
                RunStatus.ERROR,
                f"Workflow exceeded maximum of {MAX_EXECUTIONS} step executions (possible infinite loop)",
            )})
        if state.get("active_ms", 0) > WALL_BUDGET_MS:
            return Command(goto=END, update={"failure": _failure(
                RunStatus.TIMEOUT, "Workflow exceeded its time budget")})

        started = deps.now_ms()
        await deps.set_current_step(step["step_number"])
        update, goto = await run_step(step, state, deps, following)
        update["executions"] = 1
        update["active_ms"] = deps.now_ms() - started
        return Command(goto=goto, update=update)

    return node


def build(steps: list[dict], deps: Deps) -> StateGraph:
    """The graph of *steps* (as stored on a Workflow), not yet compiled."""
    graph = StateGraph(WorkflowState)
    for index, step in enumerate(steps):
        following = node_name(steps[index + 1]["step_number"]) if index + 1 < len(steps) else END
        graph.add_node(node_name(step["step_number"]), _node(steps, index, deps),
                       destinations=_destinations(step, following))
    graph.add_edge(START, node_name(steps[0]["step_number"]))
    return graph
