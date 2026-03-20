import uuid

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, String, Text, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class AlertMetric:
    """Alert metric constants."""
    ERROR_RATE = "error_rate"              # % of runs that failed in window
    CONSECUTIVE_FAILURES = "consecutive_failures"  # N failed runs in a row
    COST_PER_DAY = "cost_per_day"          # total cost in 24h window
    AVG_DURATION = "avg_duration"          # average run duration (ms) in window
    RUN_COUNT = "run_count"                # total runs in window

    ALL = frozenset({ERROR_RATE, CONSECUTIVE_FAILURES, COST_PER_DAY, AVG_DURATION, RUN_COUNT})


class AlertOperator:
    """Comparison operators."""
    GT = "gt"
    GTE = "gte"
    LT = "lt"
    LTE = "lte"

    ALL = frozenset({GT, GTE, LT, LTE})


class AlertRule(Base):
    __tablename__ = "alert_rules"
    __table_args__ = (
        Index("idx_alert_rules_user_id", "user_id"),
        Index("idx_alert_rules_user_active", "user_id", "created_at",
              postgresql_where="is_active = true"),
        Index("idx_alert_rules_agent", "agent_id",
              postgresql_where="agent_id IS NOT NULL"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    agent_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=True
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    metric: Mapped[str] = mapped_column(String(30), nullable=False)
    operator: Mapped[str] = mapped_column(String(5), nullable=False)
    threshold: Mapped[float] = mapped_column(Float, nullable=False)
    window_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60, server_default="60")
    cooldown_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60, server_default="60")

    # Delivery channels
    channel_in_app: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    channel_email: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    last_triggered_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)

    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())


class AlertEvent(Base):
    __tablename__ = "alert_events"
    __table_args__ = (
        Index("idx_alert_events_user_created_id", "user_id", "created_at", "id"),
        Index("idx_alert_events_rule", "rule_id"),
        Index("idx_alert_events_agent", "agent_id",
              postgresql_where="agent_id IS NOT NULL"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    rule_id: Mapped[str] = mapped_column(
        String, ForeignKey("alert_rules.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    agent_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("agents.id", ondelete="SET NULL"), nullable=True
    )

    metric: Mapped[str] = mapped_column(String(30), nullable=False)
    metric_value: Mapped[float] = mapped_column(Float, nullable=False)
    threshold: Mapped[float] = mapped_column(Float, nullable=False)
    operator: Mapped[str] = mapped_column(String(5), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)

    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
