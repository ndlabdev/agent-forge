"""add web push: push_subscriptions table + notification_settings.channel_push

Creates the per-device Web Push subscription store and adds a per-agent
``channel_push`` toggle mirroring ``channel_email``.

Revision ID: w1e2b3p4u5s6
Revises: p2u3s4o5p6q7
Create Date: 2026-06-14
"""

from alembic import op
import sqlalchemy as sa


revision = "w1e2b3p4u5s6"
down_revision = "p2u3s4o5p6q7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "push_subscriptions",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("endpoint", sa.Text(), nullable=False),
        sa.Column("p256dh", sa.String(256), nullable=False),
        sa.Column("auth", sa.String(256), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("idx_push_subscriptions_user", "push_subscriptions", ["user_id"])
    op.create_unique_constraint(
        "uq_push_subscriptions_endpoint", "push_subscriptions", ["endpoint"]
    )

    op.add_column(
        "notification_settings",
        sa.Column("channel_push", sa.Boolean(), server_default="false", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("notification_settings", "channel_push")
    op.drop_constraint("uq_push_subscriptions_endpoint", "push_subscriptions", type_="unique")
    op.drop_index("idx_push_subscriptions_user", table_name="push_subscriptions")
    op.drop_table("push_subscriptions")
