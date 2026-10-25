import uuid

from sqlalchemy import Boolean, ForeignKey, Index, String, TIMESTAMP, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class NotificationSetting(Base):
    __tablename__ = "notification_settings"
    __table_args__ = (
        UniqueConstraint("agent_id", "user_id", name="uq_notification_settings_agent_user"),
        Index("idx_notification_settings_user", "user_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    agent_id: Mapped[str] = mapped_column(
        String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )

    # Event toggles. By default only what needs a look: failures and
    # time-outs (docs/AGENTS_UI_PLAN.md §9, Q7) — see DEFAULTS.
    on_success: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    on_failure: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    on_timeout: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    # Channel toggles
    channel_in_app: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    channel_email: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    channel_push: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())


# What someone who never changed their settings for an agent gets.
DEFAULTS = {"on_success": False, "on_failure": True, "on_timeout": True,
            "channel_in_app": True, "channel_email": False, "channel_push": False}
