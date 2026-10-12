"""A version of a multi-step agent keeps its steps.

agent_versions.pipeline — NULL for a single-step agent, and for versions of
multi-step agents saved before this (those kept only the name and description).

Revision ID: w9v0e1r2s3n4
Revises: w8s9t0e1p2t3
Create Date: 2026-10-12
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = "w9v0e1r2s3n4"
down_revision = "w8s9t0e1p2t3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_versions", sa.Column("pipeline", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("agent_versions", "pipeline")
