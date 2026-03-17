"""Add knowledge_bases, kb_documents, agent_knowledge_bases tables

Revision ID: k5l6m7n8o9p0
Revises: j4k5l6m7n8o9
Create Date: 2026-03-17

"""

from alembic import op
import sqlalchemy as sa

revision = "k5l6m7n8o9p0"
down_revision = "j4k5l6m7n8o9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "knowledge_bases",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("total_documents", sa.Integer(), server_default="0"),
        sa.Column("total_size_bytes", sa.BigInteger(), server_default="0"),
        sa.Column("status", sa.String(20), server_default="active"),
        sa.Column("is_active", sa.Boolean(), server_default="true"),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.create_index(
        "idx_kb_user_active", "knowledge_bases", ["user_id"],
        postgresql_where=sa.text("is_active = true"),
    )
    op.create_index("idx_kb_org", "knowledge_bases", ["org_id"])

    op.create_table(
        "kb_documents",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("kb_id", sa.String(), sa.ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("storage_path", sa.String(500), nullable=False),
        sa.Column("chunk_count", sa.Integer(), server_default="0"),
        sa.Column("status", sa.String(20), server_default="pending"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("idx_kb_doc_kb", "kb_documents", ["kb_id"])
    op.create_index("idx_kb_doc_status", "kb_documents", ["kb_id", "status"])

    op.create_table(
        "agent_knowledge_bases",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("agent_id", sa.String(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kb_id", sa.String(), sa.ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("agent_id", "kb_id", name="uq_agent_kb"),
    )
    op.create_index("idx_agent_kb_agent", "agent_knowledge_bases", ["agent_id"])
    op.create_index("idx_agent_kb_kb", "agent_knowledge_bases", ["kb_id"])


def downgrade() -> None:
    op.drop_table("agent_knowledge_bases")
    op.drop_table("kb_documents")
    op.drop_table("knowledge_bases")
