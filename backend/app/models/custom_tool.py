import uuid

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, TIMESTAMP
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class CustomTool(Base):
    __tablename__ = "custom_tools"
    __table_args__ = (
        # One name per space among the tools in use: a person's own, an
        # organization's (a deleted tool's name can be given again). Agents
        # and models know a tool by its name, so two in one space would clash.
        Index("uq_custom_tools_personal_name", "user_id", "name", unique=True,
              postgresql_where="is_active = true AND org_id IS NULL"),
        Index("uq_custom_tools_org_name", "org_id", "name", unique=True,
              postgresql_where="is_active = true AND org_id IS NOT NULL"),
        Index(
            "idx_custom_tools_user_active", "user_id",
            postgresql_where="is_active = true",
        ),
        Index("idx_custom_tools_org_id", "org_id", postgresql_where="org_id IS NOT NULL"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    org_id: Mapped[str | None] = mapped_column(String, ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    input_schema: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    http_method: Mapped[str] = mapped_column(String(10), nullable=False, default="GET")
    url_template: Mapped[str] = mapped_column(Text, nullable=False)
    headers_template: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    body_template: Mapped[dict | list | None] = mapped_column(JSONB, nullable=True)
    query_params_template: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    auth_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    auth_config_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=15, server_default="15")
    # Added to an agent, it asks before running — by default when it changes
    # or deletes something (not a GET); its managers decide (docs/CUSTOM_TOOLS_PLAN.md Q2).
    ask_before: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    test_payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())
