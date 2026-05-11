import uuid
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Index, String, TIMESTAMP
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class PlatformKeyWebhook(Base):
    """Webhook endpoint registered on a platform API key."""

    __tablename__ = "platform_key_webhooks"
    __table_args__ = (
        Index("idx_pk_webhooks_api_key", "api_key_id"),
        Index("idx_pk_webhooks_key_active", "api_key_id", postgresql_where="is_active = true"),
        Index("idx_pk_webhooks_user", "user_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    api_key_id: Mapped[str] = mapped_column(
        String, ForeignKey("platform_api_keys.id", ondelete="CASCADE"), nullable=False
    )
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    events: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    # Webhook signing secret — encrypted at rest via AES-256-GCM (utils.crypto).
    # Use encrypt_api_key() at write and decrypt_api_key() at sign time.
    # See PRODUCTION_AUDIT CRIT-SEC-3.
    secret_encrypted: Mapped[str] = mapped_column(String(500), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
