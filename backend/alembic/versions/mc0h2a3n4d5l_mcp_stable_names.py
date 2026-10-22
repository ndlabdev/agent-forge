"""MCP servers: stable tool names, encrypted headers, names per space (docs/MCP_SERVERS_PLAN.md MC0).

- mcp_servers.handle: six characters, never changed; tools are named
  mcp_<handle>_<tool> (mcp_server_tools.call_name), so a server's display name
  (spaces, accents, renames) no longer breaks the agents that use it.
- agents.tools and agent_versions.tools: mcp_<server name>_<tool> becomes the
  tool's call_name — for the servers of the agent's own space.
- headers → headers_encrypted (they often carry a key).
- transport: "auto" until found out; protocol_version is kept.
- Name uniqueness: among servers in use, per space (a deleted server's name
  can be given again; two organizations' admins don't clash).

Revision ID: mc0h2a3n4d5l
Revises: pl4d2r3o4p5l
Create Date: 2026-10-22

"""
import hashlib
import json
import re
import secrets
import string

import sqlalchemy as sa
from alembic import op

revision = "mc0h2a3n4d5l"
down_revision = "pl4d2r3o4p5l"
branch_labels = None
depends_on = None

_ALPHABET = string.ascii_lowercase + string.digits
_UNSAFE = re.compile(r"[^A-Za-z0-9_-]+")


def _handle(taken: set[str]) -> str:
    while True:
        h = "".join(secrets.choice(_ALPHABET) for _ in range(6))
        if h not in taken:
            taken.add(h)
            return h


def _call_name(handle: str, tool: str) -> str:
    # As app/tools/mcp/naming.call_name (kept here: a migration doesn't change).
    safe = _UNSAFE.sub("_", tool).strip("_") or "tool"
    name = f"mcp_{handle}_{safe}"
    if len(name) <= 64 and safe == tool:
        return name
    digest = hashlib.sha256(tool.encode("utf-8")).hexdigest()[:6]
    room = 64 - 4 - len(handle) - 1 - 7
    return f"mcp_{handle}_{safe[:room]}_{digest}"


def upgrade() -> None:
    conn = op.get_bind()
    op.add_column("mcp_servers", sa.Column("handle", sa.String(8), nullable=True))
    op.add_column("mcp_servers", sa.Column("protocol_version", sa.String(20), nullable=True))
    op.add_column("mcp_servers", sa.Column("headers_encrypted", sa.Text(), nullable=True))
    op.add_column("mcp_server_tools", sa.Column("call_name", sa.String(64), nullable=True))
    op.alter_column("mcp_server_tools", "name", type_=sa.String(200))

    from app.utils.crypto import encrypt_api_key

    taken: set[str] = set()
    servers = conn.execute(sa.text("SELECT id, user_id, org_id, name, headers FROM mcp_servers")).all()
    handles: dict[str, str] = {}
    for s in servers:
        h = _handle(taken)
        handles[s.id] = h
        enc = encrypt_api_key(json.dumps(s.headers)) if s.headers else None
        conn.execute(sa.text("UPDATE mcp_servers SET handle = :h, headers_encrypted = :e WHERE id = :id"),
                     {"h": h, "e": enc, "id": s.id})

    # Old name → new name, per space: {(user_id, org_id): {old: new}}.
    renames: dict[tuple[str | None, str | None], dict[str, str]] = {}
    tools = conn.execute(sa.text(
        "SELECT t.id, t.name, t.server_id, s.name AS server_name, s.user_id, s.org_id "
        "FROM mcp_server_tools t JOIN mcp_servers s ON s.id = t.server_id")).all()
    for t in tools:
        new = _call_name(handles[t.server_id], t.name)
        conn.execute(sa.text("UPDATE mcp_server_tools SET call_name = :c WHERE id = :id"), {"c": new, "id": t.id})
        space = (None, t.org_id) if t.org_id else (t.user_id, None)
        renames.setdefault(space, {})[f"mcp_{t.server_name}_{t.name}"] = new

    def _rename(table: str, owner_sql: str) -> None:
        rows = conn.execute(sa.text(
            f"SELECT x.id, x.tools, {owner_sql} FROM {table} x "
            "WHERE EXISTS (SELECT 1 FROM jsonb_array_elements_text(x.tools) e WHERE e LIKE 'mcp\\_%')")).all()
        for row in rows:
            space = (None, row.org_id) if row.org_id else (row.user_id, None)
            table_renames = renames.get(space, {})
            new_tools = [table_renames.get(name, name) for name in row.tools]
            if new_tools != list(row.tools):
                conn.execute(sa.text(f"UPDATE {table} SET tools = CAST(:t AS jsonb) WHERE id = :id"),
                             {"t": json.dumps(new_tools), "id": row.id})

    _rename("agents", "x.user_id, x.org_id")
    _rename("agent_versions", "(SELECT a.user_id FROM agents a WHERE a.id = x.agent_id) AS user_id, "
                              "(SELECT a.org_id FROM agents a WHERE a.id = x.agent_id) AS org_id")

    op.alter_column("mcp_servers", "handle", nullable=False)
    op.alter_column("mcp_server_tools", "call_name", nullable=False)
    op.create_index("uq_mcp_servers_handle", "mcp_servers", ["handle"], unique=True)
    op.create_index("uq_mcp_server_tools_call_name", "mcp_server_tools", ["call_name"], unique=True)
    op.drop_constraint("uq_mcp_servers_user_name", "mcp_servers", type_="unique")
    op.create_index("uq_mcp_servers_personal_name", "mcp_servers", ["user_id", "name"], unique=True,
                    postgresql_where=sa.text("is_active = true AND org_id IS NULL"))
    op.create_index("uq_mcp_servers_org_name", "mcp_servers", ["org_id", "name"], unique=True,
                    postgresql_where=sa.text("is_active = true AND org_id IS NOT NULL"))
    op.drop_column("mcp_servers", "headers")
    op.alter_column("mcp_servers", "transport", server_default="auto")


def downgrade() -> None:
    from sqlalchemy.dialects.postgresql import JSONB

    from app.utils.crypto import decrypt_api_key

    conn = op.get_bind()
    op.add_column("mcp_servers", sa.Column("headers", JSONB(), nullable=False, server_default="{}"))
    for s in conn.execute(sa.text("SELECT id, headers_encrypted FROM mcp_servers WHERE headers_encrypted IS NOT NULL")).all():
        conn.execute(sa.text("UPDATE mcp_servers SET headers = CAST(:h AS jsonb) WHERE id = :id"),
                     {"h": decrypt_api_key(s.headers_encrypted), "id": s.id})
    op.alter_column("mcp_servers", "transport", server_default="sse")
    op.drop_index("uq_mcp_servers_org_name", table_name="mcp_servers")
    op.drop_index("uq_mcp_servers_personal_name", table_name="mcp_servers")
    op.create_unique_constraint("uq_mcp_servers_user_name", "mcp_servers", ["user_id", "name"])
    op.drop_index("uq_mcp_server_tools_call_name", table_name="mcp_server_tools")
    op.drop_index("uq_mcp_servers_handle", table_name="mcp_servers")
    # Agents keep their new tool names (the old ones aren't kept).
    op.drop_column("mcp_server_tools", "call_name")
    op.drop_column("mcp_servers", "headers_encrypted")
    op.drop_column("mcp_servers", "protocol_version")
    op.drop_column("mcp_servers", "handle")
