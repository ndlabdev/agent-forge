import uuid

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, TIMESTAMP, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class UsageAlert(Base):
    __tablename__ = "usage_alerts"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_usage_alerts_user"),
        Index("idx_usage_alerts_user", "user_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )

    # Low credit alert — fires when balance drops below threshold
    low_credit_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    low_credit_threshold: Mapped[int] = mapped_column(Integer, default=20, server_default="20")

    # Monthly budget cap — blocks runs when monthly spending exceeds limit (0 = unlimited)
    monthly_budget_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    monthly_budget_limit: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    # Alert channels
    alert_in_app: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    alert_email: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    # Cooldown tracking — avoid duplicate alerts
    last_low_credit_alert_at: Mapped[TIMESTAMP | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    last_budget_alert_at: Mapped[TIMESTAMP | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )

    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())
