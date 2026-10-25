"""Knowledge base documents: when their status last changed
(docs/KNOWLEDGE_BASES_UI_PLAN.md KB1).

A worker killed mid-document left it "processing" forever, and with it
"Process again" and "Replace file" refused. With the time its status last
changed, one still pending or processing long after the worker's time limit
can be processed again. Existing rows start from now.

Revision ID: kb1s2t3a4t5s
Revises: ct1a2s3k4b5f
Create Date: 2026-10-25

"""
import sqlalchemy as sa
from alembic import op

revision = "kb1s2t3a4t5s"
down_revision = "ct1a2s3k4b5f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("kb_documents", sa.Column("status_at", sa.TIMESTAMP(timezone=True), nullable=True,
                                            server_default=sa.func.now()))


def downgrade() -> None:
    op.drop_column("kb_documents", "status_at")
