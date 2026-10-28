"""A person's time zone (docs/SETTINGS_PLAN.md S4).

users.timezone: an IANA name ("Asia/Ho_Chi_Minh"). The app sets it from the
browser the first time it sees none, and Settings › Preferences changes it.
Digests (9:00) and reports (9:05) go out in it; None is UTC, as before.

Revision ID: st1t2z3o4n5e
Revises: nt1n2o3t4i5f
Create Date: 2026-10-28

"""
import sqlalchemy as sa
from alembic import op

revision = "st1t2z3o4n5e"
down_revision = "nt1n2o3t4i5f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("timezone", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "timezone")
