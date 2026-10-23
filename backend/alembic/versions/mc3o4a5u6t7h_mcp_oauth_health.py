"""MCP servers: OAuth sign-in and health (docs/MCP_SERVERS_PLAN.md MC3).

- OAuth: the registered client and the tokens (encrypted), when they expire,
  the issuer they belong to, who signed in and when, and whether it needs
  signing in again.
- Health: when it was last checked and last answered well; whom its managers
  were last told about (at most once a day per state).

Revision ID: mc3o4a5u6t7h
Revises: mc2r3e4v5i6w
Create Date: 2026-10-23

"""
import sqlalchemy as sa
from alembic import op

revision = "mc3o4a5u6t7h"
down_revision = "mc2r3e4v5i6w"
branch_labels = None
depends_on = None

TS = sa.TIMESTAMP(timezone=True)


def upgrade() -> None:
    op.add_column("mcp_servers", sa.Column("oauth_client_encrypted", sa.Text(), nullable=True))
    op.add_column("mcp_servers", sa.Column("oauth_token_encrypted", sa.Text(), nullable=True))
    op.add_column("mcp_servers", sa.Column("oauth_expires_at", TS, nullable=True))
    op.add_column("mcp_servers", sa.Column("oauth_issuer", sa.String(500), nullable=True))
    op.add_column("mcp_servers", sa.Column("oauth_signed_in_by", sa.String(), sa.ForeignKey(
        "users.id", ondelete="SET NULL", name="fk_mcp_servers_oauth_signed_in_by"), nullable=True))
    op.add_column("mcp_servers", sa.Column("oauth_signed_in_at", TS, nullable=True))
    op.add_column("mcp_servers", sa.Column("needs_sign_in", sa.Boolean(), nullable=False, server_default="false"))
    op.add_column("mcp_servers", sa.Column("last_checked_at", TS, nullable=True))
    op.add_column("mcp_servers", sa.Column("last_ok_at", TS, nullable=True))
    op.add_column("mcp_servers", sa.Column("notified_status", sa.String(20), nullable=True))
    op.add_column("mcp_servers", sa.Column("notified_at", TS, nullable=True))
    # The health check takes the servers checked longest ago first.
    op.create_index("idx_mcp_servers_checked", "mcp_servers", ["last_checked_at"],
                    postgresql_where=sa.text("is_active = true"))


def downgrade() -> None:
    op.drop_index("idx_mcp_servers_checked", table_name="mcp_servers")
    op.drop_constraint("fk_mcp_servers_oauth_signed_in_by", "mcp_servers", type_="foreignkey")
    for col in ("notified_at", "notified_status", "last_ok_at", "last_checked_at", "needs_sign_in",
                "oauth_signed_in_at", "oauth_signed_in_by", "oauth_issuer", "oauth_expires_at",
                "oauth_token_encrypted", "oauth_client_encrypted"):
        op.drop_column("mcp_servers", col)
