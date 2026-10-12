"""Workflows become agents with steps; the workflow tables go away.

Nothing is thrown away before the tables are dropped:

- every workflow → an agent with the same owner, name, description and steps
  (agents.pipeline)
- every workflow run → a run of that agent (same id, mode "pipeline"), with
  its outcome, times and what its steps cost (runs.pipeline)
- the runs its steps made → children of that run (parent_run_id, and
  pipeline_step where the step was recorded)
- its approval requests → requests of that run

A workflow run that had not ended (none is expected: nothing starts one any
more) is recorded as an error — its executor is gone.

Then dropped: tables workflows and workflow_runs; runs.workflow_run_id and
runs.workflow_step; approval_requests.workflow_run_id (run_id and agent_id are
required again).

Not reversible: a downgrade can't tell which agents and runs were workflows
once they are ordinary rows. Restore from a backup taken before upgrading.

Revision ID: w7n8o9w0f1l2
Revises: w6p7i8d9x0a1
Create Date: 2026-10-12
"""
from alembic import op
import sqlalchemy as sa


revision = "w7n8o9w0f1l2"
down_revision = "w6p7i8d9x0a1"
branch_labels = None
depends_on = None

_PROMPT = "(This agent runs its steps.)"


def upgrade() -> None:
    conn = op.get_bind()

    # A workflow run that never ended can't be continued by anything now.
    conn.execute(sa.text("""
        UPDATE workflow_runs
        SET status = 'error',
            error_message = 'Ended when workflows became agents with steps',
            completed_at = COALESCE(completed_at, now())
        WHERE status NOT IN ('success', 'error', 'timeout')
    """))

    # 1. Each workflow → an agent with steps. The mapping lives in a temp table.
    conn.execute(sa.text("""
        CREATE TEMP TABLE workflow_agents ON COMMIT DROP AS
        SELECT id AS workflow_id, gen_random_uuid()::text AS agent_id FROM workflows
    """))
    conn.execute(sa.text("""
        INSERT INTO agents (id, user_id, name, description, system_prompt, model_preference, tools, pipeline,
                            max_steps, max_budget, is_active, is_public, total_runs, success_rate,
                            created_at, updated_at)
        SELECT m.agent_id, w.user_id, w.name, w.description, :prompt, 'auto', '[]'::jsonb, w.steps,
               10, 0.50, w.is_active, false,
               (SELECT count(*) FROM workflow_runs r WHERE r.workflow_id = w.id),
               COALESCE((SELECT round(100.0 * count(*) FILTER (WHERE r.status = 'success') / NULLIF(count(*), 0), 2)
                         FROM workflow_runs r WHERE r.workflow_id = w.id), 0),
               w.created_at, w.updated_at
        FROM workflows w JOIN workflow_agents m ON m.workflow_id = w.id
        WHERE jsonb_typeof(w.steps) = 'array' AND jsonb_array_length(w.steps) > 0
    """), {"prompt": _PROMPT})

    # 2. Each workflow run → a run of that agent, keeping its id. The run
    #    itself costs nothing: its steps' runs (below) already carry the cost.
    conn.execute(sa.text("""
        INSERT INTO runs (id, agent_id, user_id, task, status, result, error_message, steps, mode, pipeline,
                          duration_ms, started_at, completed_at, created_at)
        SELECT r.id, m.agent_id, r.user_id, r.input, r.status, r.result, r.error_message, '[]'::jsonb, 'pipeline',
               jsonb_build_object(
                   'steps', COALESCE(r.steps, w.steps),
                   'current_step', r.current_step,
                   'total_steps', r.total_steps,
                   'credits', r.total_credits_used,
                   'cost', r.total_cost::float8),
               r.duration_ms, r.started_at, r.completed_at, r.created_at
        FROM workflow_runs r
        JOIN workflows w ON w.id = r.workflow_id
        JOIN workflow_agents m ON m.workflow_id = w.id
        JOIN agents a ON a.id = m.agent_id
    """))

    # Stop rather than drop history: every workflow run must have been carried over.
    lost = conn.execute(sa.text(
        "SELECT count(*) FROM workflow_runs r WHERE NOT EXISTS (SELECT 1 FROM runs WHERE runs.id = r.id)"
    )).scalar()
    if lost:
        raise RuntimeError(f"{lost} workflow run(s) could not be turned into runs (a workflow without steps?)")

    # 3. The runs its steps made hang under it.
    conn.execute(sa.text("""
        UPDATE runs c
        SET parent_run_id = c.workflow_run_id, root_run_id = c.workflow_run_id, depth = 1,
            pipeline_step = c.workflow_step
        FROM runs p
        WHERE c.workflow_run_id IS NOT NULL AND p.id = c.workflow_run_id AND c.parent_run_id IS NULL
    """))

    # 4. Its approval requests are requests of that run. (The "one target"
    #    rule goes first: for a moment a request names both.)
    op.drop_constraint("ck_approvals_one_target", "approval_requests", type_="check")
    conn.execute(sa.text("""
        UPDATE approval_requests ap
        SET run_id = p.id, agent_id = p.agent_id, tool_name = 'pipeline_approval',
            tool_input = ap.tool_input || jsonb_build_object('agent_name', a.name)
        FROM runs p JOIN agents a ON a.id = p.agent_id
        WHERE ap.workflow_run_id IS NOT NULL AND p.id = ap.workflow_run_id
    """))
    # (A request whose workflow run could not be carried over has nothing to belong to.)
    conn.execute(sa.text("DELETE FROM approval_requests WHERE run_id IS NULL OR agent_id IS NULL"))

    # 5. Now nothing refers to the workflow tables.
    op.drop_index("idx_approvals_workflow_run", table_name="approval_requests", if_exists=True)
    op.drop_column("approval_requests", "workflow_run_id")
    op.alter_column("approval_requests", "run_id", existing_type=sa.String(), nullable=False)
    op.alter_column("approval_requests", "agent_id", existing_type=sa.String(), nullable=False)

    op.drop_index("idx_runs_workflow_run", table_name="runs", if_exists=True)
    op.drop_index("idx_runs_workflow_run_id", table_name="runs", if_exists=True)
    op.drop_column("runs", "workflow_run_id")
    op.drop_column("runs", "workflow_step")

    op.drop_table("workflow_runs")
    op.drop_table("workflows")


def downgrade() -> None:
    raise NotImplementedError(
        "Workflows were turned into agents with steps and their tables dropped; "
        "restore from a backup taken before this migration."
    )
