import uuid

from sqlalchemy import Boolean, CheckConstraint, Integer, String, Text, ForeignKey, TIMESTAMP, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class Workflow(Base):
    __tablename__ = "workflows"
    __table_args__ = (
        Index("idx_workflows_user_created", "user_id", "created_at"),
        Index(
            "idx_workflows_user_active_created", "user_id", "created_at",
            postgresql_where="is_active = true",
        ),
        Index("idx_workflows_steps_gin", "steps", postgresql_using="gin", postgresql_ops={"steps": "jsonb_path_ops"}),
        CheckConstraint("total_runs >= 0", name="ck_workflows_total_runs_non_neg"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    steps: Mapped[list] = mapped_column(JSONB, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    total_runs: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())
