"""Custom tools: one name per space, among tools in use (docs/CUSTOM_TOOLS_PLAN.md C9).

A name was unique per person who made it: two admins could give an
organization two tools of one name (a run then offered the model two tools
with the same name, and the provider refused it), while one person couldn't
have a personal tool and an organization's tool of the same name. Now, like
MCP servers: unique among a person's own tools in use, and among an
organization's — and a deleted tool's name can be given again.

Two tools of one organization already sharing a name keep working: the
older keeps its name, the later ones get "_2", "_3"… (agents that have
them are updated alike).

Revision ID: ct0n1a2m3e4s
Revises: mc4u5s6a7g8e
Create Date: 2026-10-24

"""
import sqlalchemy as sa
from alembic import op

revision = "ct0n1a2m3e4s"
down_revision = "mc4u5s6a7g8e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    clashes = conn.execute(sa.text("""
        SELECT id, org_id, name, row_number() OVER (PARTITION BY org_id, name ORDER BY created_at, id) AS n
        FROM custom_tools WHERE is_active AND org_id IS NOT NULL
    """)).all()
    for row in clashes:
        if row.n == 1:
            continue
        new = f"{row.name[:46]}_{row.n}"
        conn.execute(sa.text("UPDATE custom_tools SET name = :new WHERE id = :id"), {"new": new, "id": row.id})
        conn.execute(sa.text("""
            UPDATE agents SET tools = (
                SELECT jsonb_agg(CASE WHEN t = to_jsonb(CAST(:old AS text)) THEN to_jsonb(CAST(:new AS text)) ELSE t END)
                FROM jsonb_array_elements(tools) t)
            WHERE org_id = :org AND tools ? :old
        """), {"old": row.name, "new": new, "org": row.org_id})
    op.drop_constraint("uq_custom_tools_user_name", "custom_tools", type_="unique")
    op.create_index("uq_custom_tools_personal_name", "custom_tools", ["user_id", "name"], unique=True,
                    postgresql_where=sa.text("is_active = true AND org_id IS NULL"))
    op.create_index("uq_custom_tools_org_name", "custom_tools", ["org_id", "name"], unique=True,
                    postgresql_where=sa.text("is_active = true AND org_id IS NOT NULL"))


def downgrade() -> None:
    op.drop_index("uq_custom_tools_org_name", table_name="custom_tools")
    op.drop_index("uq_custom_tools_personal_name", table_name="custom_tools")
    op.create_unique_constraint("uq_custom_tools_user_name", "custom_tools", ["user_id", "name"])
