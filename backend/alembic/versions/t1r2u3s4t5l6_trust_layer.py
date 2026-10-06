"""Trust layer: structured output, guardrails, trace exports.

- agents.output_schema / runs.output — JSON answers matching a schema
- agents.guardrails / runs.guardrail_events — per-agent safety checks
- trace_exports — where a user's run traces are sent (OTLP/HTTP)

Revision ID: t1r2u3s4t5l6
Revises: s3c4r5e6t7b8
Create Date: 2026-10-06
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "t1r2u3s4t5l6"
down_revision = "s3c4r5e6t7b8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("output_schema", postgresql.JSONB(), nullable=True))
    op.add_column("agents", sa.Column("guardrails", postgresql.JSONB(), nullable=True))
    op.add_column("runs", sa.Column("output", postgresql.JSONB(), nullable=True))
    op.add_column("runs", sa.Column("guardrail_events", postgresql.JSONB(), nullable=True))
    op.create_table(
        "trace_exports",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("endpoint", sa.String(500), nullable=False),
        sa.Column("headers_encrypted", sa.Text(), nullable=True),
        sa.Column("header_names", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("include_content", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("last_status", sa.String(20), nullable=True),
        sa.Column("last_error", sa.String(300), nullable=True),
        sa.Column("last_export_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_trace_exports_user", "trace_exports", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_trace_exports_user", table_name="trace_exports")
    op.drop_table("trace_exports")
    op.drop_column("runs", "guardrail_events")
    op.drop_column("runs", "output")
    op.drop_column("agents", "guardrails")
    op.drop_column("agents", "output_schema")
