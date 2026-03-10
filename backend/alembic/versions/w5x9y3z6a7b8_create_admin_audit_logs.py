"""Create admin_audit_logs table.

Revision ID: w5x9y3z6a7b8
Revises: v4w8x2y5z6a7
Create Date: 2026-03-10

"""
from alembic import op
import sqlalchemy as sa

revision = "w5x9y3z6a7b8"
down_revision = "v4w8x2y5z6a7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "admin_audit_logs",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("admin_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("target_type", sa.String(50), nullable=False),
        sa.Column("target_id", sa.String(), nullable=False),
        sa.Column("changes", sa.Text(), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("idx_admin_audit_admin_created", "admin_audit_logs", ["admin_id", "created_at"])
    op.create_index("idx_admin_audit_target", "admin_audit_logs", ["target_type", "target_id"])


def downgrade() -> None:
    op.drop_index("idx_admin_audit_target", table_name="admin_audit_logs")
    op.drop_index("idx_admin_audit_admin_created", table_name="admin_audit_logs")
    op.drop_table("admin_audit_logs")
