import uuid

from sqlalchemy import Boolean, ForeignKey, Index, String, Text, TIMESTAMP, text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        Index("idx_notifications_user_unread", "user_id", "created_at", postgresql_where="is_read = false"),
        Index("idx_notifications_user_created", "user_id", "created_at"),
        Index("idx_notifications_agent", "agent_id", postgresql_where=text("agent_id IS NOT NULL")),
        Index("idx_notifications_run", "run_id", postgresql_where=text("run_id IS NOT NULL")),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    agent_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("agents.id", ondelete="SET NULL"), nullable=True
    )
    run_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("runs.id", ondelete="SET NULL"), nullable=True
    )

    event: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Where it leads, when the place that made it knows better than its kind
    # (an alert's incident, an MCP server): core/notify.link_for.
    link: Mapped[str | None] = mapped_column(String(300), nullable=True)

    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())


# Every committed Notification reaches its person's live channel (the hook).
from app.core import notify as _notify  # noqa: E402,F401
