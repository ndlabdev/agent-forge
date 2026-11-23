"""The guardrails a run gets from the run that started it (core/guardrails.py).

runs.guard_floor: a sub-agent's run (delegation) or a multi-step agent's
step keeps at least its caller's guardrails — {"config": {...},
"tainted_by": "..."}. NULL for a run nobody started.

Revision ID: gf1l2o3o4r5
Revises: ss1h2a3r4e5d
Create Date: 2026-11-23

"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "gf1l2o3o4r5"
down_revision = "ss1h2a3r4e5d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("guard_floor", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("runs", "guard_floor")
