"""Limits on one run: steps, tool calls, and how long it may take."""

MAX_STEPS = 15
MAX_TOOL_CALLS = 20
TIMEOUT_SECONDS = 120
# Hard ceiling on the extra wall-clock an approval/collaboration run may add to
# the engine deadline. Must keep TIMEOUT_SECONDS + this strictly under
# run_agent_task's Celery soft_time_limit (3300s) — otherwise the worker is
# SIGKILLed mid-run, the task is re-queued, and the still-RUNNING run risks being
# re-executed. See reliability audit.
MAX_EXTRA_TIMEOUT_SECONDS = 2880  # 48 min


# Longest a single approval may block a worker when the run can't suspend
# (nested runs: a multi-step agent's steps, delegation children, A/B, eval). Equals the
# approval timeout ceiling from before runs could suspend, so inline behaviour
# is unchanged even though suspending runs now allow much longer timeouts.
MAX_INLINE_APPROVAL_WAIT_SECONDS = 3600
