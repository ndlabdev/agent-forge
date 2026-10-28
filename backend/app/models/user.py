from sqlalchemy import String, Boolean, ForeignKey, Integer, CheckConstraint, Index, TIMESTAMP
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
import uuid

from app.core.database import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("credits >= 0", name="ck_users_credits_non_negative"),
        # One account per address, whatever its letters' case (schemas/auth.Email).
        CheckConstraint("email = lower(email)", name="ck_users_email_lower"),
        Index(
            "ix_users_oauth_provider",
            "oauth_provider",
            "oauth_provider_id",
            unique=True,
            postgresql_where="oauth_provider IS NOT NULL",
        ),
        Index("idx_users_tier", "tier"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    name: Mapped[str | None] = mapped_column(String(100))
    # How they show on public pages (Gallery listings, reviews); unset → first
    # name and last initial (core/marketplace_safety.public_name).
    public_name: Mapped[str | None] = mapped_column(String(60), nullable=True)
    tier: Mapped[str] = mapped_column(String(20), default="free", server_default="'free'")
    # Free tier signup grant — see docs/PRICING.md. 150 credits ≈ 150 runs on the
    # fast models (the only ones Free can use), enough to evaluate the platform.
    credits: Mapped[int] = mapped_column(Integer, default=150, server_default="150")
    oauth_provider: Mapped[str | None] = mapped_column(String(20), nullable=True)
    oauth_provider_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    stripe_customer_id: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    subscription_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    active_org_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    totp_secret: Mapped[str | None] = mapped_column(String(500), nullable=True)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    backup_codes: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    email_notifications: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # Kinds of notification turned off in the app ("Turn off this kind";
    # docs/NOTIFICATIONS_PLAN.md N5): still made, never listed or counted.
    notification_mutes: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    # IANA name; digests and reports go out at 9:00 in it (None: UTC). The app
    # sets it from the browser the first time (docs/SETTINGS_PLAN.md S4).
    timezone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    email_digest: Mapped[str] = mapped_column(String(10), default="off", server_default="'off'")
    # Scheduled analytics report: "off" | "weekly" | "monthly"
    email_report_frequency: Mapped[str] = mapped_column(String(10), default="off", server_default="off")
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    last_login_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())
