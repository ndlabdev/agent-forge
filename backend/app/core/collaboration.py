"""Agent-to-agent collaboration — the bounds of a delegation tree and the
arithmetic of its deadline.

A coordinator hands sub-tasks to other agents (tools/delegate.py). Calls it
makes in one turn run at the same time (fan-out, engine/tool_executor.py) and
come back in order (fan-in). The whole tree runs INLINE inside the root run's
Celery task (run_agent: soft limit 3300 s), so the root's engine deadline is
the master clock:

    root deadline D = TIMEOUT_SECONDS (120) + COLLAB_TREE_BUDGET_SECONDS (450) = 570 s

Every run carries the absolute time it must be done by (deadline_at). A child
gets

    child deadline = min(now + its own engine budget,  caller deadline − FAN_IN_RESERVE_SECONDS)

so its caller always keeps FAN_IN_RESERVE_SECONDS (60 s ≈ 2 × p99 of a final
answer, 29.6 s, measured on recorded runs) to read the results and answer —
from the children that finished — instead of being killed with them. A child
that reaches its deadline ends as `timeout` on its own (its credits released),
never cancelled mid-run and left `running`. No child starts with less than
MIN_CHILD_SECONDS left. Depth 2 nests the same rule: a grandchild ends
≥ 2 × 60 s before the root's deadline.

Why parallel changes the budget: one after another, k children cost the sum
of their times — 3 leaf children at their 120 s engine limit are 360 s of the
coordinator's 570 s, leaving 210 s for its own turns, and a late third child
is squeezed. Side by side they cost the longest one: ≤ 120 s, so the
coordinator keeps ≥ 390 s. The deadline rule above is what keeps the parallel
case safe: children that start together all end by D − 60 s at the latest.

Shared limits hold under concurrency (tools/delegate.py admits a child under a
lock per tree): at most MAX_CHILD_RUNS children, and cost spent plus the
max_budget of every child still running plus the new child's ≤
MAX_TREE_COST_USD — a reservation, since a running child's cost is only known
when it ends.
"""

from __future__ import annotations

# Max delegation depth: coordinator (0) → sub (1) → sub-sub (2).
MAX_DELEGATION_DEPTH = 2

# Tree-wide cap on the total number of child runs across the whole delegation
# tree (counted via runs.root_run_id, under a lock: children start in parallel).
MAX_CHILD_RUNS = 3

# Wall-clock budget (seconds) for the whole delegation tree, added to the root
# run's engine timeout (570 s). TIMEOUT_SECONDS + this stays under the 600 s
# the default Celery task allows (run_agent itself allows 3300 s).
COLLAB_TREE_BUDGET_SECONDS = 450

# The caller's time to read its children's results and answer (see above).
FAN_IN_RESERVE_SECONDS = 60
# A child isn't started with less time than this before its deadline.
MIN_CHILD_SECONDS = 30
# The delegate tool waits this much past a child's deadline for it to end on
# its own (record its timeout) before giving up on it.
CHILD_STOP_GRACE_SECONDS = 15


def child_deadline(caller_deadline_at: float | None, own_budget_seconds: float, now: float) -> float:
    """When a child run must be done by (seconds since the epoch)."""
    own = now + own_budget_seconds
    if caller_deadline_at is None:
        return own
    return min(own, caller_deadline_at - FAN_IN_RESERVE_SECONDS)


# Max characters of a child run's result fed back to the coordinator, so a
# verbose sub-agent can't blow the coordinator's context window.
MAX_DELEGATION_RESULT_CHARS = 8_000

# Hard ceiling (USD) on the cumulative engine cost of a whole delegation tree.
# Backstop on top of MAX_CHILD_RUNS in case sub-agents have high per-run budgets.
MAX_TREE_COST_USD = 10.0

# Orphaned delegation children are reclaimed by the general stuck-run reaper
# (workers/tasks/recovery.py: _reap_stuck_runs), which covers every run type.
