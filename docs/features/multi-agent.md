# Multi-agent: parallel tool calls, fan-out / fan-in, shared state

How an agent's work runs at the same time — the tool calls of one model turn,
and the sub-agents a coordinator calls — and how the limits of a delegation
tree (cost, time, depth) still hold when it does.

Code: [`engine/tool_executor.py`](../../backend/app/core/engine/tool_executor.py),
[`core/collaboration.py`](../../backend/app/core/collaboration.py),
[`tools/delegate.py`](../../backend/app/tools/delegate.py),
[`tools/shared_state.py`](../../backend/app/tools/shared_state.py).
Older design: [AGENT_COLLABORATION_DESIGN.md](../AGENT_COLLABORATION_DESIGN.md).

## 1. Parallel tool calls

When the model asks for several tools in one turn, consecutive calls of tools
marked `parallel_safe` run together (`asyncio.gather`, at most
`TOOL_CALL_CONCURRENCY` = 4; `1` restores one at a time). Marked: the tools
that only read — `web_search`, `web_scrape`, `pdf_read`, `calculator`,
`json_transform`, `regex_tool`, `code_execute` (sandboxed), `search_knowledge`,
`read_document`, `read_shared_state` — and `delegate_to_agent`, which guards
its own shared limits. A new tool is sequential until marked.

Runs alone, in order, as before:

| Call | Why |
|---|---|
| a tool that needs approval | a pause must find every call before it done (the snapshot's `index` and `results`) |
| a tool holding a live session (browser) or asking for approval per call | one page, one person deciding |
| with guardrails locking acting tools after an injection, a tool such a lock could apply to (`RunGuard.may_lock`) | in order, an earlier call's result could have locked it |
| `write_shared_state` | a run's own writes keep their order |

A group's results are checked by guardrails, recorded and given back to the
model in the calls' order, whatever order they finish in. Each record keeps
its own start and duration and a `parallel_group`.

**Measured** (`backend/scripts/bench_parallel_tools.py` replays recorded runs
through the real engine: each model turn waits its recorded latency, each
tool its recorded duration, `parallel_safe` as the real tool):

| | One at a time | Parallel | |
|---|---|---|---|
| Tool time in steps with ≥ 2 parallel-safe calls (9 steps) | 32.8 s | 16.4 s | −50% |
| Whole runs with a multi-tool step (12 runs) | 393 s | 376 s | −4% |

Model calls are most of a run's time (p50 2.0 s, p90 11 s per call, 2,307
calls), so the gain is the tool phase's; it grows with agents that search or
read several sources per turn.

## 2. Fan-out / fan-in

A coordinator (collaboration on) calls `delegate_to_agent` several times in
one turn: the child runs start together (fan-out) and their results come back
in the order it asked (fan-in). A child that fails or runs out of time is one
error result among the others; the coordinator answers from what it has.

Measured (`tests/test_fan_out_pg.py`, real runs and delegate tool, model
faked): three children thinking 1.0 s, 1.5 s and 2.0 s — 4.9 s one after
another, 2.2 s side by side (−56%): the longest child, not the sum.

The tree runs inside the root run's task, as before (asyncio; the children
wait on model and tool I/O, so no separate orchestrator is needed).

### Limits under concurrency

Unchanged: depth ≤ 2, ≤ 3 child runs per tree, $10 per tree, 570 s for the
root. What changed is how they are enforced, because calls now start at the
same time:

- **Count and cost** are checked and the child created under one lock per
  tree (`pg_advisory_xact_lock` on the root run). Without it, calls of one
  turn each count the others' children as not there yet, and more than
  three start (the test fails without the lock).
- **Cost is reserved**: a running child's cost is known only when it ends, so
  admission counts cost spent + the `max_budget` of every child still running
  + the new child's ≤ $10. Children with a $4 budget: two run, the third is
  refused while they do.

### Time: the 570 s budget, recomputed

The root's deadline is `TIMEOUT_SECONDS (120) + COLLAB_TREE_BUDGET_SECONDS (450) = 570 s`.
Every run now carries the absolute time it must end by, and a child gets

```
child deadline = min(now + its own budget,  caller deadline − FAN_IN_RESERVE_SECONDS)
```

- `FAN_IN_RESERVE_SECONDS = 60`: the caller's time to read the results and
  answer. A final answer takes p50 2.0 s, p90 7.6 s, p99 29.6 s (1,850
  recorded); 60 s is about twice the p99.
- A child isn't started with less than `MIN_CHILD_SECONDS = 30` left.
- A child that reaches its deadline ends as `timeout` on its own (credits
  released), instead of being cancelled with its caller and left `running`
  for the reaper. The delegate tool waits 15 s past it as a backstop.
- Depth 2 nests the rule: a grandchild ends ≥ 120 s before the root's deadline.

Why parallel changes the arithmetic: in turn, children cost the sum of their
times — three leaf children at their 120 s limit take 360 s of the 570 s,
leaving the coordinator 210 s for its own turns, and the third is squeezed.
Side by side they cost the longest: ≤ 120 s, leaving ≥ 390 s. And the
deadline rule guarantees that children started together end by 510 s, so the
coordinator always answers before 570 s — with the children that finished.

Tested (`test_fan_out_pg.py`): root deadline 10 s, reserve 4 s, children of
0.5 s, 30 s and 0.5 s → the slow child ends as `timeout` at ~6 s (not at its
own 10 s, which would take the coordinator down), the coordinator answers
from the other two at ~6 s.

## 3. Shared state

Sub-agents running side by side can't see each other's conversation. The
agents of one delegation tree share notes (`run_shared_state`, keyed by the
root run, deleted with it):

- `write_shared_state(key, value, expected_version?)` — `expected_version`
  applies the write only if the note is still that version (0: only if new),
  so two agents changing one note don't overwrite each other silently.
- `read_shared_state(key?)` — one note with its version and writer, or all
  of them (≤ 8,000 characters).
- ≤ 32 keys per tree, ≤ 4,000 characters per note; writes serialized under
  the tree's lock.
- Given only to runs of a delegation tree (a coordinator, its sub-agents),
  not a multi-step agent's steps. A note is another agent's text: guardrails
  scan what is read like any tool result. Both count as read-only for dry
  runs (nothing leaves the tree).

Tested (`test_shared_state_pg.py`, `test_fan_out_pg.py`): versions; six
writers updating from the same version — one applies, five are told (without
the lock all six "succeed", a lost update); creation races; the key limit;
trees isolated; children running in parallel leave notes the coordinator
reads at fan-in.

## 4. Not done

- Debate pattern (agents answering each other in rounds).
- A multi-step agent called as a sub-agent doesn't get its caller's deadline
  yet (the delegate tool's wait still bounds it).
- The delegation tree on the run page shows children as they start; nothing
  marks which ran side by side, nor the shared notes.
