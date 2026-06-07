"""add users.email_report_frequency for scheduled analytics reports

Revision ID: r1e2p3o4r5t6
Revises: a1g2e3n4t5a6
Create Date: 2026-06-07
"""

from alembic import op
import sqlalchemy as sa


revision = "r1e2p3o4r5t6"
down_revision = "a1g2e3n4t5a6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "email_report_frequency",
            sa.String(length=10),
            server_default="off",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "email_report_frequency")
