"""Drop platform_key_webhooks: they could be registered but were never sent.

Agent webhooks (agent_webhooks / webhook_deliveries) are the one way a run's
end is sent out. On dev the table held no rows.

Revision ID: wq7d8r9o0p1k
Revises: wp6t7r8i9g0r
Create Date: 2026-10-15

"""
import importlib.util
from pathlib import Path

from alembic import op

revision = "wq7d8r9o0p1k"
down_revision = "wp6t7r8i9g0r"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS platform_key_webhooks")


def _migration(name: str):
    path = Path(__file__).with_name(name)
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def downgrade() -> None:
    # The empty table, as the migrations that made it left it.
    _migration("d1e2v3w4h5k6_add_platform_key_webhooks.py").upgrade()
    _migration("p1l2t3w4h5s6_encrypt_platform_webhook_secrets.py").upgrade()
