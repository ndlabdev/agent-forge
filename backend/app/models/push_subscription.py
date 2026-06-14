import uuid

from sqlalchemy import ForeignKey, Index, String, Text, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class PushSubscription(Base):
    """A browser Web Push subscription for a user (one row per device/browser).

    ``p256dh`` and ``auth`` are the subscription's public key material from the
    Push API — not secrets — and are stored as-is (standard for web-push). The
    only secret is the server-side VAPID private key, which lives in env config.
    ``endpoint`` is validated against an allowlist of known push-service hosts
    before insert (see app/api/v1/push.py) to prevent SSRF at send time.
    """

    __tablename__ = "push_subscriptions"
    __table_args__ = (
        Index("idx_push_subscriptions_user", "user_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )

    # Unique so re-subscribing the same browser upserts instead of duplicating.
    endpoint: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    p256dh: Mapped[str] = mapped_column(String(256), nullable=False)
    auth: Mapped[str] = mapped_column(String(256), nullable=False)

    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
