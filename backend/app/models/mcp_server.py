import uuid

from sqlalchemy import (
    Boolean, CHAR, ForeignKey, Index, String, Text, TIMESTAMP,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


def _new_handle() -> str:
    from app.tools.mcp.naming import new_handle
    return new_handle()


class McpServer(Base):
    __tablename__ = "mcp_servers"
    __table_args__ = (
        # One name per space among the servers in use: a person's own, an
        # organization's (a deleted server's name can be given again).
        Index("uq_mcp_servers_personal_name", "user_id", "name", unique=True,
              postgresql_where="is_active = true AND org_id IS NULL"),
        Index("uq_mcp_servers_org_name", "org_id", "name", unique=True,
              postgresql_where="is_active = true AND org_id IS NOT NULL"),
        Index("uq_mcp_servers_handle", "handle", unique=True),
        Index(
            "idx_mcp_servers_user_active", "user_id", "created_at",
            postgresql_where="is_active = true",
        ),
        Index("idx_mcp_servers_org_active", "org_id", "created_at",
              postgresql_where="is_active = true AND org_id IS NOT NULL"),
        Index("idx_mcp_servers_checked", "last_checked_at", postgresql_where="is_active = true"),
        # The Apps page: a space's connection to an app (docs/CONNECTIONS_PLAN.md).
        Index("idx_mcp_servers_app", "app_key", "user_id", "org_id",
              postgresql_where="is_active = true AND app_key IS NOT NULL"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    org_id: Mapped[str | None] = mapped_column(String, ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    # Connected from the Apps page: its key in tools/mcp/directory.yaml (one
    # connection per app and space); None for a server added by its URL.
    app_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # Six characters, given once and never changed: part of its tools' names
    # (tools/mcp/naming.py), so renaming the server breaks no agent.
    handle: Mapped[str] = mapped_column(String(8), nullable=False, default=lambda: _new_handle())
    # What it was found to speak: "auto" (not yet known) | "streamable_http" | "sse".
    transport: Mapped[str] = mapped_column(String(20), nullable=False, default="auto", server_default="auto")
    protocol_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    auth_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    auth_config_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Its own headers, encrypted (they often carry a key): the API shows names only.
    headers_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    last_discovered_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # OAuth (auth_type "oauth", tools/mcp/oauth.py): the client registered
    # with its authorization server and the tokens — encrypted JSON, never
    # sent back — bound to that server (issuer). One sign-in for the server:
    # an organization's is its owner's or an admin's (Q5).
    oauth_client_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    oauth_token_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    oauth_expires_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    oauth_issuer: Mapped[str | None] = mapped_column(String(500), nullable=True)
    oauth_signed_in_by: Mapped[str | None] = mapped_column(
        String, ForeignKey("users.id", ondelete="SET NULL", name="fk_mcp_servers_oauth_signed_in_by"), nullable=True)
    oauth_signed_in_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    # Its sign-in stopped working (refused, revoked, never done): someone must sign in again.
    needs_sign_in: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Health (tools/mcp/health.py): the last check (discovery, a run's call)
    # and the last that went well; what its managers were last told, and when.
    last_checked_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    last_ok_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    notified_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    notified_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())


class McpServerTool(Base):
    __tablename__ = "mcp_server_tools"
    __table_args__ = (
        UniqueConstraint("server_id", "name", name="uq_mcp_server_tools_server_name"),
        Index("uq_mcp_server_tools_call_name", "call_name", unique=True),
        Index("idx_mcp_server_tools_server_id", "server_id"),
        Index(
            "idx_mcp_server_tools_server_enabled", "server_id",
            postgresql_where="is_enabled = true",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    server_id: Mapped[str] = mapped_column(String, ForeignKey("mcp_servers.id", ondelete="CASCADE"), nullable=False)
    # Its name on the server (what tools/call sends) …
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    # … and the name agents and models know it by: mcp_<handle>_<name> (tools/mcp/naming.py).
    call_name: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    input_schema: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    output_schema: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # What the server says the tool does (readOnlyHint, destructiveHint…).
    # Untrusted: shown, never relied on (docs/MCP_SERVERS_PLAN.md §7.3).
    annotations: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # Trust (tools/mcp/trust.py): "new" (never approved), "approved",
    # "changed" (its definition differs from the approved one), "gone" (the
    # server no longer lists it). Only an approved, enabled tool reaches a run.
    state: Mapped[str] = mapped_column(String(12), nullable=False, default="new", server_default="new")
    current_hash: Mapped[str | None] = mapped_column(CHAR(64), nullable=True)
    approved_hash: Mapped[str | None] = mapped_column(CHAR(64), nullable=True)
    # What was approved (trust.row_definition), to show a changed tool's diff.
    approved_def: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # Warnings about its description: [{code, detail}] (tools/mcp/trust.flags).
    flags: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    # Added to an agent, it asks before running — unless whoever manages the
    # server marked it read-only (False here).
    ask_before: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())
