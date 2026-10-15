"""Webhook trigger tokens are kept hashed; a webhook can turn any JSON it is
sent into its task (a template).

Existing tokens are hashed in place, so URLs already handed out keep working;
the plain token is no longer stored (a new one is shown once, on Regenerate).

Revision ID: wp6t7r8i9g0r
Revises: wo5d6e7l8i9v
Create Date: 2026-10-15

"""
import sqlalchemy as sa
from alembic import op

revision = "wp6t7r8i9g0r"
down_revision = "wo5d6e7l8i9v"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_webhooks", sa.Column("trigger_token_hash", sa.String(64), nullable=True))
    op.add_column("agent_webhooks", sa.Column("token_hint", sa.String(8), nullable=True))
    op.add_column("agent_webhooks", sa.Column("task_template", sa.Text(), nullable=True))
    op.execute(
        "UPDATE agent_webhooks SET trigger_token_hash = encode(sha256(convert_to(trigger_token, 'UTF8')), 'hex'), "
        "token_hint = right(trigger_token, 4) WHERE trigger_token IS NOT NULL"
    )
    op.alter_column("agent_webhooks", "trigger_token_hash", nullable=False)
    op.create_index("idx_webhooks_trigger_hash", "agent_webhooks", ["trigger_token_hash"], unique=True)
    op.drop_index("idx_webhooks_trigger_active", table_name="agent_webhooks")
    op.drop_index("idx_webhooks_trigger_token", table_name="agent_webhooks")
    op.drop_column("agent_webhooks", "trigger_token")


def downgrade() -> None:
    # The plain tokens are gone: each webhook gets an unusable placeholder
    # (regenerate to use it again).
    op.add_column("agent_webhooks", sa.Column("trigger_token", sa.String(), nullable=True))
    op.execute("UPDATE agent_webhooks SET trigger_token = 'revoked-' || id")
    op.alter_column("agent_webhooks", "trigger_token", nullable=False)
    op.create_index("idx_webhooks_trigger_token", "agent_webhooks", ["trigger_token"], unique=True)
    op.create_index("idx_webhooks_trigger_active", "agent_webhooks", ["trigger_token"],
                    postgresql_where=sa.text("is_active = true"))
    op.drop_index("idx_webhooks_trigger_hash", table_name="agent_webhooks")
    op.drop_column("agent_webhooks", "task_template")
    op.drop_column("agent_webhooks", "token_hint")
    op.drop_column("agent_webhooks", "trigger_token_hash")
