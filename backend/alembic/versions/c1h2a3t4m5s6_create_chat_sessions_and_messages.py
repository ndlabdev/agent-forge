"""create chat sessions and messages

Revision ID: c1h2a3t4m5s6
Revises: d1e2b3u4g5m6
Create Date: 2026-05-11
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "c1h2a3t4m5s6"
down_revision = "d1e2b3u4g5m6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chat_sessions",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("agent_id", sa.String(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False, server_default="New conversation"),
        sa.Column("message_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_cost", sa.DECIMAL(10, 6), nullable=False, server_default="0"),
        sa.Column("last_message_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_chat_sessions_user_agent", "chat_sessions", ["user_id", "agent_id", "updated_at"])
    op.create_index("idx_chat_sessions_agent", "chat_sessions", ["agent_id"])
    op.create_index("idx_chat_sessions_user_recency", "chat_sessions", ["user_id", "last_message_at"])

    op.create_table(
        "chat_messages",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("session_id", sa.String(), sa.ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("run_id", sa.String(), sa.ForeignKey("runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("attachments", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cost", sa.DECIMAL(10, 6), nullable=False, server_default="0"),
        sa.Column("error", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_chat_messages_session_seq", "chat_messages", ["session_id", "sequence"])
    op.create_index("idx_chat_messages_run", "chat_messages", ["run_id"])


def downgrade() -> None:
    op.drop_index("idx_chat_messages_run", table_name="chat_messages")
    op.drop_index("idx_chat_messages_session_seq", table_name="chat_messages")
    op.drop_table("chat_messages")
    op.drop_index("idx_chat_sessions_user_recency", table_name="chat_sessions")
    op.drop_index("idx_chat_sessions_agent", table_name="chat_sessions")
    op.drop_index("idx_chat_sessions_user_agent", table_name="chat_sessions")
    op.drop_table("chat_sessions")
