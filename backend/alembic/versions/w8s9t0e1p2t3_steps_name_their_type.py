"""Every stored step names its type.

Steps written before step types existed have no "step_type" (they are agent
steps). Agents and runs converted from workflows carry such steps; give them
the key, so everything that reads steps sees one shape.

Revision ID: w8s9t0e1p2t3
Revises: w7n8o9w0f1l2
Create Date: 2026-10-12
"""
from alembic import op
import sqlalchemy as sa


revision = "w8s9t0e1p2t3"
down_revision = "w7n8o9w0f1l2"
branch_labels = None
depends_on = None

# A step list with "step_type": "agent" added to the steps that lack it.
_TYPED = """
    (SELECT jsonb_agg(CASE WHEN s ? 'step_type' THEN s ELSE s || '{{"step_type": "agent"}}'::jsonb END ORDER BY n)
     FROM jsonb_array_elements({steps}) WITH ORDINALITY AS t(s, n))
"""
_HAS_UNTYPED = "EXISTS (SELECT 1 FROM jsonb_array_elements({steps}) s WHERE NOT s ? 'step_type')"


def upgrade() -> None:
    conn = op.get_bind()
    conn.execute(sa.text(f"""
        UPDATE agents SET pipeline = {_TYPED.format(steps="pipeline")}
        WHERE jsonb_typeof(pipeline) = 'array' AND {_HAS_UNTYPED.format(steps="pipeline")}
    """))
    conn.execute(sa.text(f"""
        UPDATE runs SET pipeline = jsonb_set(pipeline, '{{steps}}', {_TYPED.format(steps="pipeline->'steps'")})
        WHERE jsonb_typeof(pipeline->'steps') = 'array' AND {_HAS_UNTYPED.format(steps="pipeline->'steps'")}
    """))


def downgrade() -> None:
    # The key says what was already true; nothing to undo.
    pass
