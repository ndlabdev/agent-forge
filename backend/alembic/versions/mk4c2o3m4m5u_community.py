"""Community listings (docs/MARKETPLACE_PLAN.md MK4): who publishes a listing and
from what, each version's review and scan report, reports, and a person's public name.

Revision ID: mk4c2o3m4m5u
Revises: mk3u2p3d4a5t
Create Date: 2026-10-21

"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "mk4c2o3m4m5u"
down_revision = "mk3u2p3d4a5t"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("public_name", sa.String(60), nullable=True))

    op.add_column("listings", sa.Column("owner_user_id", sa.String(), nullable=True))
    op.add_column("listings", sa.Column("owner_org_id", sa.String(), nullable=True))
    op.add_column("listings", sa.Column("source_agent_id", sa.String(), nullable=True))
    op.add_column("listings", sa.Column("source_prompt_id", sa.String(), nullable=True))
    op.add_column("listings", sa.Column("review_note", sa.Text(), nullable=True))
    op.create_foreign_key("fk_listings_owner_user", "listings", "users", ["owner_user_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_listings_owner_org", "listings", "organizations", ["owner_org_id"], ["id"],
                          ondelete="SET NULL")
    op.create_foreign_key("fk_listings_source_agent", "listings", "agents", ["source_agent_id"], ["id"],
                          ondelete="SET NULL")
    op.create_foreign_key("fk_listings_source_prompt", "listings", "prompt_templates", ["source_prompt_id"], ["id"],
                          ondelete="SET NULL")
    op.create_index("idx_listings_owner_user", "listings", ["owner_user_id"],
                    postgresql_where=sa.text("owner_user_id IS NOT NULL"))
    op.create_index("idx_listings_source_agent", "listings", ["source_agent_id"],
                    postgresql_where=sa.text("source_agent_id IS NOT NULL"))

    op.add_column("listing_versions", sa.Column("review_status", sa.String(20), nullable=False,
                                                server_default="published"))
    op.add_column("listing_versions", sa.Column("scan_report", postgresql.JSONB(), nullable=True))
    op.create_index("idx_listing_versions_pending", "listing_versions", ["published_at"],
                    postgresql_where=sa.text("review_status = 'pending'"))

    op.create_table(
        "listing_reports",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("listing_id", sa.String(), sa.ForeignKey("listings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reason", sa.String(30), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("resolved_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("resolution", sa.String(30), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("listing_id", "user_id", name="uq_listing_reports_listing_user"),
    )
    op.create_index("idx_listing_reports_open", "listing_reports", ["listing_id"],
                    postgresql_where=sa.text("resolved_at IS NULL"))


def downgrade() -> None:
    op.drop_table("listing_reports")
    op.drop_index("idx_listing_versions_pending", table_name="listing_versions")
    op.drop_column("listing_versions", "scan_report")
    op.drop_column("listing_versions", "review_status")
    op.drop_index("idx_listings_source_agent", table_name="listings")
    op.drop_index("idx_listings_owner_user", table_name="listings")
    for fk in ("fk_listings_source_prompt", "fk_listings_source_agent", "fk_listings_owner_org", "fk_listings_owner_user"):
        op.drop_constraint(fk, "listings", type_="foreignkey")
    for col in ("review_note", "source_prompt_id", "source_agent_id", "owner_org_id", "owner_user_id"):
        op.drop_column("listings", col)
    op.drop_column("users", "public_name")
