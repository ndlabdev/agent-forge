"""Agent-to-agent collaboration — safety constants and shared helpers.

The runtime delegation tool (L1) lives here too; this module defines the bounds
that keep a delegation tree from exhausting cost, recursion depth, or the Celery
soft-time-limit (600s).

Timing model — everything in a tree runs INLINE inside the root run's single
Celery task, so the root run's own engine timeout is the master deadline:

    root engine timeout = TIMEOUT_SECONDS (120) + COLLAB_TREE_BUDGET_SECONDS (450)
                        = 570s  <  Celery soft_time_limit (600s)

The delegate tool waits up to COLLAB_TREE_BUDGET_SECONDS for a child subtree —
deliberately larger than a leaf child's own 120s engine timeout so a legitimately
running child is never cancelled mid-flight. The real bounds are: each run's own
engine timeout, MAX_CHILD_RUNS (cost/count), and the root's 570s master deadline.
"""

from __future__ import annotations

# Max delegation depth: coordinator (0) → sub (1) → sub-sub (2).
MAX_DELEGATION_DEPTH = 2

# Tree-wide cap on the total number of child runs across the whole delegation
# tree (counted via runs.root_run_id). Bounds total cost to ~(1 + N) * max_budget.
MAX_CHILD_RUNS = 3

# Wall-clock budget (seconds) for the whole delegation tree. Added to the root
# run's engine timeout and used as the delegate tool's timeout. Must keep
# TIMEOUT_SECONDS + this strictly under the Celery soft-time-limit (600s).
COLLAB_TREE_BUDGET_SECONDS = 450

# Max characters of a child run's result fed back to the coordinator, so a
# verbose sub-agent can't blow the coordinator's context window.
MAX_DELEGATION_RESULT_CHARS = 8_000

# Hard ceiling (USD) on the cumulative engine cost of a whole delegation tree.
# Backstop on top of MAX_CHILD_RUNS in case sub-agents have high per-run budgets.
MAX_TREE_COST_USD = 10.0

# A delegation child run (root_run_id set) can't legitimately stay active beyond
# its engine deadline (≤570s) — and children are approval-free, so they never
# wait on a human. Any child still active past this generous threshold is an
# orphan (its parent task died mid-flight); the reaper reclaims it + refunds.
# Comfortably above the Celery hard time-limit (660s) so live runs are never hit.
ORPHAN_CHILD_REAP_AFTER_SECONDS = 900
