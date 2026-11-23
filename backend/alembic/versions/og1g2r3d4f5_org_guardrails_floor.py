"""An organization's minimum guardrails (docs/GUARDRAILS_PLAN.md G4).

organizations.guardrails_floor: a guardrails config its owner or admins set;
every run of the organization's agents keeps at least it. NULL: none.

Revision ID: og1g2r3d4f5
Revises: gf1l2o3o4r5
Create Date: 2026-11-23

"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "og1g2r3d4f5"
down_revision = "gf1l2o3o4r5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("organizations", sa.Column("guardrails_floor", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("organizations", "guardrails_floor")
