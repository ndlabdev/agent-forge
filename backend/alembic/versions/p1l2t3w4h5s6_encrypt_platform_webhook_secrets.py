"""encrypt platform_key_webhooks.secret at rest

Renames `secret` → `secret_encrypted` and migrates existing plaintext values
through the application's AES-256-GCM helper (`utils.crypto.encrypt_api_key`).

See PRODUCTION_AUDIT CRIT-SEC-3.

Revision ID: p1l2t3w4h5s6
Revises: c1h2a3t4m5s6
Create Date: 2026-05-11
"""

from alembic import op
import sqlalchemy as sa


revision = "p1l2t3w4h5s6"
down_revision = "c1h2a3t4m5s6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Widen column to fit the AES-GCM ciphertext + base64 + nonce
    op.alter_column(
        "platform_key_webhooks", "secret",
        existing_type=sa.String(length=64),
        type_=sa.String(length=500),
        existing_nullable=False,
    )

    # Encrypt existing plaintext secrets in-place using the same helper the
    # application uses at runtime. Imported inside the function so Alembic can
    # parse the file even if app deps are unavailable during alembic --offline.
    from app.utils.crypto import encrypt_api_key

    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, secret FROM platform_key_webhooks")).fetchall()
    for row in rows:
        existing = row.secret
        if existing is None or existing == "":
            continue
        # If already encrypted (contains base64 nonce prefix length > 64), skip
        if len(existing) > 64:
            continue
        encrypted = encrypt_api_key(existing)
        conn.execute(
            sa.text("UPDATE platform_key_webhooks SET secret = :enc WHERE id = :id"),
            {"enc": encrypted, "id": row.id},
        )

    op.alter_column(
        "platform_key_webhooks", "secret",
        new_column_name="secret_encrypted",
    )


def downgrade() -> None:
    # No automated downgrade — original plaintext is destroyed. Restore from
    # backup if needed. Column rename is reversible structurally:
    op.alter_column(
        "platform_key_webhooks", "secret_encrypted",
        new_column_name="secret",
    )
    op.alter_column(
        "platform_key_webhooks", "secret",
        existing_type=sa.String(length=500),
        type_=sa.String(length=64),
        existing_nullable=False,
    )
