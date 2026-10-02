"""Add prompt-cache pricing columns to ai_models.

Both columns are NULLABLE with no default, so this is a metadata-only change
(no table rewrite, no lock beyond the brief ALTER). NULL means "derive from
input_price using the provider's default cache multiplier" — existing rows
keep working unchanged.

Revision ID: c4c8e2p1r5c6
Revises: w1e2b3p4u5s6
Create Date: 2026-10-01
"""
from alembic import op
import sqlalchemy as sa


revision = "c4c8e2p1r5c6"
down_revision = "w1e2b3p4u5s6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ai_models", sa.Column("cache_read_price", sa.DECIMAL(10, 4), nullable=True))
    op.add_column("ai_models", sa.Column("cache_write_price", sa.DECIMAL(10, 4), nullable=True))


def downgrade() -> None:
    op.drop_column("ai_models", "cache_write_price")
    op.drop_column("ai_models", "cache_read_price")
