"""The Gallery (docs/MARKETPLACE_PLAN.md MK1): listings, their fixed versions,
and installs.

`listings.search_tsv` — full text over name, summary, description and category,
unaccented (`f_unaccent`, from v1e2c3t4o5r6), GIN-indexed.

Revision ID: mk1g2a3l4l5e
Revises: mk0a1s2r3c4e
Create Date: 2026-10-20

"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "mk1g2a3l4l5e"
down_revision = "mk0a1s2r3c4e"
branch_labels = None
depends_on = None

_TSV = ("to_tsvector('simple', f_unaccent(name || ' ' || summary || ' ' || coalesce(description, '') "
        "|| ' ' || category))")


def upgrade() -> None:
    op.create_table(
        "listings",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("slug", sa.String(80), nullable=False, unique=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("source", sa.String(20), nullable=False, server_default="official"),
        sa.Column("status", sa.String(20), nullable=False, server_default="published"),
        sa.Column("category", sa.String(30), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("summary", sa.String(300), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("icon", sa.String(50), nullable=False),
        sa.Column("current_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("idx_listings_status_category", "listings", ["status", "category"])
    op.execute(f"ALTER TABLE listings ADD COLUMN search_tsv tsvector GENERATED ALWAYS AS ({_TSV}) STORED")
    op.execute("CREATE INDEX idx_listings_tsv ON listings USING gin (search_tsv)")

    op.create_table(
        "listing_versions",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("listing_id", sa.String(), sa.ForeignKey("listings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(), nullable=False),
        sa.Column("requirements", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("example", postgresql.JSONB(), nullable=True),
        sa.Column("evals", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("content_hash", sa.CHAR(64), nullable=False),
        sa.Column("changelog", sa.Text(), nullable=True),
        sa.Column("published_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("listing_id", "version", name="uq_listing_versions_listing_version"),
    )

    op.create_table(
        "listing_installs",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("listing_id", sa.String(), sa.ForeignKey("listings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True),
        sa.Column("agent_id", sa.String(), sa.ForeignKey("agents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("prompt_template_id", sa.String(), sa.ForeignKey("prompt_templates.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("idx_listing_installs_listing_user", "listing_installs", ["listing_id", "user_id"])
    op.create_index("idx_listing_installs_user", "listing_installs", ["user_id", "created_at"])
    op.create_index("idx_listing_installs_agent", "listing_installs", ["agent_id"],
                    postgresql_where=sa.text("agent_id IS NOT NULL"))


def downgrade() -> None:
    op.drop_table("listing_installs")
    op.drop_table("listing_versions")
    op.drop_table("listings")
