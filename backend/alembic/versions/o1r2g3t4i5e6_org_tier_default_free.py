"""org tier defaults to free (new orgs); existing orgs grandfathered

Closes — for all NEW organizations — the entitlement leak where every org
defaulted to tier="business" (granting paid-tier model routing, 100x
concurrency, and higher multimodal limits for free, especially via BYOK). Orgs
are promoted to a paid tier only by the Stripe org-subscription webhook now.

DELIBERATELY NON-DESTRUCTIVE: existing organizations are left untouched. A blind
"reset every org with no stripe_subscription_id to free" would also strip any
org an admin had comped manually (tier set without a Stripe subscription) — i.e.
it could remove a legitimate user's entitlements, which we never want. Pre-launch
the number of exploited orgs is ~0, so grandfathering is safe; if a retroactive
cleanup is ever needed it should be a reviewed, audited one-off — not a blanket
migration.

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
    # New default for fresh inserts only. Existing rows are intentionally left
    # as-is to avoid stripping any legitimate/comped org's entitlements.
    op.alter_column("organizations", "tier", server_default="free")


def downgrade() -> None:
    op.alter_column("organizations", "tier", server_default="business")
