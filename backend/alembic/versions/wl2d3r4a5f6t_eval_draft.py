"""An eval can test unsaved agent settings: eval_runs.draft.

Revision ID: wl2d3r4a5f6t
Revises: wk1d2r3o4p5a
Create Date: 2026-10-14

"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "wl2d3r4a5f6t"
down_revision = "wk1d2r3o4p5a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Nullable, no default: adding it rewrites nothing.
    op.add_column("eval_runs", sa.Column("draft", JSONB, nullable=True))


def downgrade() -> None:
    op.drop_column("eval_runs", "draft")
