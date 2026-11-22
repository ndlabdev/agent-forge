from sqlalchemy import String, Boolean, Integer, Numeric, Text, ForeignKey, DECIMAL, TIMESTAMP, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
import uuid

from app.core.database import Base


class Agent(Base):
    __tablename__ = "agents"
    __table_args__ = (
        Index("idx_agents_user_active", "user_id", postgresql_where="is_active = true"),
        Index(
            "idx_agents_user_created", "user_id", "created_at",
            postgresql_where="is_active = true",
        ),
        Index(
            "idx_agents_public_active", "created_at",
            postgresql_where="is_public = true AND is_active = true",
        ),
        Index("idx_agents_model_preference", "model_preference"),
        Index("idx_agents_pipeline", "id", postgresql_where="pipeline IS NOT NULL"),
        Index(
            "ix_agents_prompt_template", "prompt_template_id",
            postgresql_where="prompt_template_id IS NOT NULL",
        ),
        Index("idx_agents_source", "source_agent_id", postgresql_where="source_agent_id IS NOT NULL"),
        Index("idx_agents_trash", "deleted_at",
              postgresql_where="is_active = false AND deleted_at IS NOT NULL AND purged_at IS NULL"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    org_id: Mapped[str | None] = mapped_column(String, ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    prompt_template_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("prompt_templates.id", ondelete="SET NULL"), nullable=True,
    )
    prompt_version_pinned: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prompt_template_values: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    model_preference: Mapped[str] = mapped_column(String(50), default="auto")
    tools: Mapped[list] = mapped_column(JSONB, default=list)
    approval_config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # Agent-to-agent collaboration: {enabled, allowed_agent_ids: [...], pattern}
    collaboration_config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # Calling the agent from outside over MCP / A2A (app/interop):
    # {"mcp": bool, "a2a": bool, "tool_name": str, "tool_description": str}.
    # Off unless the owner turns it on.
    interop: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # Memory (core/memory.py): use the owner's notes / remember people. Off unless turned on.
    memory_notes: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false", default=False)
    memory_people: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false", default=False)
    # Structured output: JSON Schema the final answer must match (core/structured.py).
    output_schema: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # Safety checks: {"pii": {...}, "injection": {...}, "blocked_terms": {...}} (core/guardrails.py).
    guardrails: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # A multi-step agent: its steps, run in order instead of the model loop
    # (workers/pipeline_runner.py). Each agent step names a single-step agent.
    # (none_as_null: "no steps" must be SQL NULL — queries and the partial index
    # test `pipeline IS NULL` — not a JSON null.)
    pipeline: Mapped[list | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    max_steps: Mapped[int] = mapped_column(Integer, default=10)
    max_budget: Mapped[float] = mapped_column(DECIMAL(10, 4), default=0.50)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_public: Mapped[bool] = mapped_column(Boolean, default=False)
    clone_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # The public agent this one was cloned from — who may review it, and (later)
    # where its updates come from (docs/MARKETPLACE_PLAN.md).
    source_agent_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)
    avg_rating: Mapped[float] = mapped_column(Numeric(3, 2), default=0, server_default="0")
    review_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    total_runs: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # When a run of it last finished: the list's "Recently used" (workers/tasks.run_finish._update_agent_stats).
    last_run_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    # The trash (docs/AGENTS_UI_PLAN.md §7): deleted when / by whom — restorable
    # for 30 days; purged_at: its memory was removed, it can't be restored. The
    # row stays (runs reference it, ON DELETE CASCADE).
    deleted_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    deleted_by: Mapped[str | None] = mapped_column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    purged_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    success_rate: Mapped[float] = mapped_column(DECIMAL(5, 2), default=0, server_default="0")
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())
