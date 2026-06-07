"""org tier defaults to free; reset never-subscribed orgs from business to free

Closes the entitlement leak where every newly-created organization defaulted to
tier="business" (granting paid-tier model routing, 100x concurrency, and higher
multimodal limits — for free, especially via BYOK). Orgs are promoted to a paid
tier only by the Stripe org-subscription webhook now.

Revision ID: o1r2g3t4i5e6
Revises: e1v2a3l4h5r6
Create Date: 2026-06-07
"""

from alembic import op


revision = "o1r2g3t4i5e6"
down_revision = "e1v2a3l4h5r6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # New default for fresh inserts.
    op.alter_column("organizations", "tier", server_default="free")
    # Reclaim paid tier from orgs that never actually subscribed. An org with a
    # real subscription has stripe_subscription_id set; everything else (default
    # business, or credit-pack-only) drops to free until it subscribes.
    op.execute(
        "UPDATE organizations SET tier = 'free' "
        "WHERE stripe_subscription_id IS NULL AND tier <> 'free'"
    )


def downgrade() -> None:
    op.alter_column("organizations", "tier", server_default="business")
