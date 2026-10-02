"""runs.retrieval_usage — embedding / rerank calls made for a run.

Counts, tokens and estimated USD cost of the retrieval helper calls. The
platform pays these (not part of total_cost or credits); stored so the cost
of retrieval is visible per run. Nullable JSONB: metadata-only ALTER.

Revision ID: r4u5s6a7g8e9
Revises: e3x4a5m6p7l8
Create Date: 2026-10-02
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "r4u5s6a7g8e9"
down_revision = "e3x4a5m6p7l8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("retrieval_usage", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("runs", "retrieval_usage")
