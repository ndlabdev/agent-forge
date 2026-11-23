import uuid

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, String, Text, TIMESTAMP, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class AlertMetric:
    """Alert metric constants."""
    ERROR_RATE = "error_rate"              # % of runs that failed in window
    CONSECUTIVE_FAILURES = "consecutive_failures"  # N failed runs in a row
    COST_PER_DAY = "cost_per_day"          # provider cost ($) in the last 24 h
    CREDITS_PER_DAY = "credits_per_day"    # credits spent in the last 24 h
    AVG_DURATION = "avg_duration"          # average run duration (ms) in window
    RUN_COUNT = "run_count"                # total runs in window
    # runs in window where guardrails saw something suspicious (a likely prompt
    # injection, a prompt leak, a refused destination, the rule of two) or blocked
    GUARDRAIL_FLAGS = "guardrail_flags"

    ALL = frozenset({ERROR_RATE, CONSECUTIVE_FAILURES, COST_PER_DAY, CREDITS_PER_DAY, AVG_DURATION, RUN_COUNT,
                     GUARDRAIL_FLAGS})


class AlertOperator:
    """Comparison operators."""
    GT = "gt"
    GTE = "gte"
    LT = "lt"
    LTE = "lte"

    ALL = frozenset({GT, GTE, LT, LTE})


class AlertState:
    """Where a rule stands, as of its last check (docs/ALERTS_PLAN.md A2)."""
    OK = "ok"            # checked: nothing wrong
    FIRING = "firing"    # an incident of it is open
    QUIET = "quiet"      # nothing to measure (no runs in its window)


class AlertRule(Base):
    __tablename__ = "alert_rules"
    __table_args__ = (
        Index("idx_alert_rules_user_id", "user_id"),
        Index("idx_alert_rules_user_org", "user_id", "org_id"),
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
    # The space it watches: your own agents (None) or an organization's. A
    # rule with no agent watches each agent of that space on its own.
    org_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    metric: Mapped[str] = mapped_column(String(30), nullable=False)
    operator: Mapped[str] = mapped_column(String(5), nullable=False)
    threshold: Mapped[float] = mapped_column(Float, nullable=False)
    window_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60, server_default="60")
    # Before incidents (A2): the least time between two alerts. Kept, unused.
    cooldown_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60, server_default="60")
    # An error rate over fewer finished runs is no rate.
    min_runs: Mapped[int] = mapped_column(Integer, nullable=False, default=5, server_default="5")
    # While an incident lasts, tell again every so often (0: never — None
    # would take the default).
    remind_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True, default=1440, server_default="1440")
    notify_resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    # Snoozed: incidents are kept, nobody is told, until then.
    muted_until: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)

    # Delivery channels
    channel_in_app: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    channel_email: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    last_triggered_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    state: Mapped[str] = mapped_column(String(10), nullable=False, default=AlertState.QUIET, server_default=AlertState.QUIET)
    # For one agent, its value; for every agent of a space, the worst.
    last_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_checked_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)

    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())


class AlertIncident(Base):
    """A rule's condition held, from when it began to when it ended — about
    one agent (a rule on every agent of a space has one per agent). What was
    sent along the way is its AlertEvents."""
    __tablename__ = "alert_incidents"
    __table_args__ = (
        Index("idx_alert_incidents_user_started", "user_id", "started_at"),
        # One open incident per rule and agent.
        Index("uq_alert_incidents_open", "rule_id", text("coalesce(agent_id, '')"), unique=True,
              postgresql_where=text("ended_at IS NULL"), sqlite_where=text("ended_at IS NULL")),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    rule_id: Mapped[str] = mapped_column(String, ForeignKey("alert_rules.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    org_id: Mapped[str | None] = mapped_column(String, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True)
    agent_id: Mapped[str | None] = mapped_column(String, ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)

    started_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=func.now())
    ended_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    value: Mapped[float] = mapped_column(Float, nullable=False)   # as last measured
    peak: Mapped[float] = mapped_column(Float, nullable=False)
    # Why and since when (agent name, failing since, reasons, latest failed
    # runs, schedules on), refreshed with each reminder; {"migrated": true}
    # for one made from the alerts sent before incidents.
    context: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    muted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    reminders: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    last_notified_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)


class AlertEventKind:
    STARTED = "started"
    REMINDER = "reminder"
    RESOLVED = "resolved"


class AlertEvent(Base):
    __tablename__ = "alert_events"
    __table_args__ = (
        Index("idx_alert_events_user_created_id", "user_id", "created_at", "id"),
        Index("idx_alert_events_rule", "rule_id"),
        Index("idx_alert_events_incident", "incident_id"),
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
    # What it told: an incident began, is still on, or ended.
    kind: Mapped[str] = mapped_column(String(10), nullable=False, default=AlertEventKind.STARTED,
                                      server_default=AlertEventKind.STARTED)
    incident_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("alert_incidents.id", ondelete="CASCADE"), nullable=True
    )

    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
