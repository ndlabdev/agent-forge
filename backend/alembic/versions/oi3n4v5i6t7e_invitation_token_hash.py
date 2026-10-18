"""Invitations keep only a hash of their token, and their email in lower case
(docs/ORG_PLAN.md O3, F19): the link is sent and shown once, never stored —
someone who reads the database can't join an organization with it.

Existing invitations keep working: their token is replaced by its hash.

Revision ID: oi3n4v5i6t7e
Revises: os2h3a4r5e6d
Create Date: 2026-10-18

"""
from alembic import op

revision = "oi3n4v5i6t7e"
down_revision = "os2h3a4r5e6d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE org_invitations SET token = encode(sha256(convert_to(token, 'UTF8')), 'hex'), "
               "email = lower(email)")


def downgrade() -> None:
    # A hash can't be turned back into its token: pending invitations no longer
    # open by their link (the email addresses stay in lower case).
    op.execute("DELETE FROM org_invitations WHERE accepted_at IS NULL")
