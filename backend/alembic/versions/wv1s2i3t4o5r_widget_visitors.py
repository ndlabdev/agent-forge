"""Widget visitors: each browser's conversation with a widget, found by the
SHA-256 of a token only that browser holds, and its own daily message count.

Revision ID: wv1s2i3t4o5r
Revises: wt0w1i2d3g4e
Create Date: 2026-10-16

"""
import sqlalchemy as sa
from alembic import op

revision = "wv1s2i3t4o5r"
down_revision = "wt0w1i2d3g4e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "widget_visitors",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("widget_id", sa.String(), sa.ForeignKey("agent_widgets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        # The conversation it is in now; the owner deleting it starts a new one.
        sa.Column("chat_session_id", sa.String(), sa.ForeignKey("chat_sessions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("day", sa.Date(), nullable=True),
        sa.Column("messages_today", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_seen_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("idx_widget_visitors_token", "widget_visitors", ["widget_id", "token_hash"], unique=True)
    op.create_index("idx_widget_visitors_session", "widget_visitors", ["chat_session_id"])
    op.create_index("idx_widget_visitors_seen", "widget_visitors", ["last_seen_at"])


def downgrade() -> None:
    op.drop_table("widget_visitors")
