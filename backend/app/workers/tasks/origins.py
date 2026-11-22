"""Where a run came from, when that limits what it may do (an eval's runs, a
website visitor's runs) — and what its child runs inherit.
"""





# Set while an eval runs its cases: those runs are measurements, not work the
# owner asked for — they don't count in the agent's statistics, notify, or call
# webhooks. (Runs started inside the same task, such as a step's run, inherit it.)
# Runs made by an eval, and the runs made under them (steps, delegation):
# tools run as dry runs (tools/dry_run.py). Children inherit it (inherit_origin).
EVAL_ORIGIN = "eval"


# A website visitor's run through an agent's widget (core/widgets.py): its tools
# are limited. Children inherit it, so a step's or a delegated run is too.
WIDGET_ORIGIN = "widget"


def inherit_origin(parent_origin: str | None) -> str | None:
    """What a child run's origin is: an eval's stays an eval's, a widget's stays
    a widget's (both limit what the run may do); other origins (MCP, A2A, a
    webhook) name where a conversation started and stay on the top run."""
    return parent_origin if parent_origin in (EVAL_ORIGIN, WIDGET_ORIGIN) else None
