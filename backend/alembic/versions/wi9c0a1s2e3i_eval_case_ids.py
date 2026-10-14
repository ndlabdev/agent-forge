"""Eval results that can be trusted: case ids, suite revisions, agent versions, repeats.

- every case of a suite gets an ``id`` (kept when the suite is edited), so an
  eval compares a case with the same case, not with whatever is in its place;
- ``eval_suites.revision`` goes up when the cases change; an eval records
  the revision it ran (``eval_runs.suite_revision``) and the agent version it
  tested (``eval_runs.agent_version``);
- ``eval_runs.repeats``: each case run 1 or 3 times (``eval_case_results.attempt``);
  a case whose runs disagree is counted in ``eval_runs.flaky``.

Revision ID: wi9c0a1s2e3i
Revises: wh8j9u0d1g2e
Create Date: 2026-10-14
"""
import json
import secrets

from alembic import op
import sqlalchemy as sa


revision = "wi9c0a1s2e3i"
down_revision = "wh8j9u0d1g2e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE eval_suites ADD COLUMN IF NOT EXISTS revision INTEGER NOT NULL DEFAULT 1")
    op.execute("""
        ALTER TABLE eval_runs
          ADD COLUMN IF NOT EXISTS agent_version INTEGER,
          ADD COLUMN IF NOT EXISTS suite_revision INTEGER,
          ADD COLUMN IF NOT EXISTS repeats INTEGER NOT NULL DEFAULT 1,
          ADD COLUMN IF NOT EXISTS flaky INTEGER NOT NULL DEFAULT 0
    """)
    op.execute("ALTER TABLE eval_case_results ADD COLUMN IF NOT EXISTS attempt INTEGER NOT NULL DEFAULT 0")
    # Ids for the cases of the suites there are (a handful in practice).
    conn = op.get_bind()
    for suite_id, cases in conn.execute(sa.text("SELECT id, cases FROM eval_suites")).all():
        changed = False
        for case in cases or []:
            if isinstance(case, dict) and not case.get("id"):
                case["id"] = secrets.token_hex(4)
                changed = True
        if changed:
            conn.execute(sa.text("UPDATE eval_suites SET cases = CAST(:c AS JSONB) WHERE id = :i"),
                         {"c": json.dumps(cases), "i": suite_id})


def downgrade() -> None:
    op.execute("ALTER TABLE eval_case_results DROP COLUMN IF EXISTS attempt")
    op.execute("ALTER TABLE eval_runs DROP COLUMN IF EXISTS flaky, DROP COLUMN IF EXISTS repeats, "
               "DROP COLUMN IF EXISTS suite_revision, DROP COLUMN IF EXISTS agent_version")
    op.execute("ALTER TABLE eval_suites DROP COLUMN IF EXISTS revision")
