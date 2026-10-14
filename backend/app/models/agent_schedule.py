import uuid

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class AgentSchedule(Base):
    __tablename__ = "agent_schedules"
    __table_args__ = (
        Index(
            "idx_schedules_next_run", "next_run_at",
            postgresql_where="is_active = true",
        ),
        Index("idx_schedules_agent_user", "agent_id", "user_id"),
        Index("idx_schedules_user", "user_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    agent_id: Mapped[str] = mapped_column(String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    cron_expression: Mapped[str] = mapped_column(String(100), nullable=False)
    task_description: Mapped[str] = mapped_column(Text, nullable=False)
    timezone: Mapped[str] = mapped_column(String(50), default="UTC")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    next_run_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    last_run_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    total_runs: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # How its latest run ended (workers/schedule_runner.py on_run_ended).
    last_run_id: Mapped[str | None] = mapped_column(String, ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    last_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Failed runs in a row; at MAX_FAILURES_IN_A_ROW the schedule pauses itself.
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Why it is paused when the system paused it: failures | access_lost (None: by a person, or active).
    paused_reason: Mapped[str | None] = mapped_column(String(20), nullable=True)
    paused_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Times it came due and did not run: credits | concurrency | still_running | late.
    skipped_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_skipped_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    last_skip_reason: Mapped[str | None] = mapped_column(String(20), nullable=True)
    skip_notified: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Where a run's result goes besides the run page: in_app | email; on always | failure.
    deliver: Mapped[str] = mapped_column(String(10), default="in_app", server_default="in_app")
    deliver_on: Mapped[str] = mapped_column(String(10), default="always", server_default="always")
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())
