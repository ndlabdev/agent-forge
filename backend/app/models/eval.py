import uuid

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, String, Text, TIMESTAMP
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class EvalStatus:
    """Eval-run status constants."""
    DRAFT = "draft"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    # Ended without running every case (out of time, or interrupted for good):
    # the totals cover only the cases that ran.
    PARTIAL = "partial"

    ACTIVE = frozenset({DRAFT, RUNNING})
    TERMINAL = frozenset({COMPLETED, FAILED, CANCELLED, PARTIAL})
    ALL = ACTIVE | TERMINAL


class EvalSuite(Base):
    """A named set of golden test cases for an agent.

    `cases` is a JSONB list of:
        { "input": str, "assertions": [ {type, value?, criteria?} ] }
    assertion.type ∈ contains | not_contains | equals | regex | judge
    (judge uses `criteria` — a rubric for the LLM judge).
    """
    __tablename__ = "eval_suites"
    __table_args__ = (
        Index("idx_eval_suites_agent_user", "agent_id", "user_id", "created_at"),
        Index("idx_eval_suites_user", "user_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    agent_id: Mapped[str] = mapped_column(String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    cases: Mapped[list] = mapped_column(JSONB, default=list)
    # Goes up when the cases change; an eval records the revision it ran.
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    # Run by itself shortly after every change to the agent (workers/eval_runner.auto_run).
    auto_run: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())


class EvalRun(Base):
    """One execution of a suite's cases against the agent."""
    __tablename__ = "eval_runs"
    __table_args__ = (
        Index("idx_eval_runs_suite", "suite_id", "created_at"),
        Index("idx_eval_runs_agent_user", "agent_id", "user_id", "created_at"),
        Index(
            "idx_eval_runs_active", "suite_id", "status",
            postgresql_where="status IN ('draft', 'running')",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    suite_id: Mapped[str] = mapped_column(String, ForeignKey("eval_suites.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str] = mapped_column(String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # Optional baseline eval-run to compare against for regression detection.
    # What was tested: the agent's version and the suite's revision at the start.
    agent_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    suite_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Each case run this many times (1 or 3); cases whose runs disagree are flaky.
    repeats: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    flaky: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Cases run at once (workers/eval_runner.py; capped by plan).
    concurrency: Mapped[int] = mapped_column(Integer, default=3, server_default="3")
    baseline_run_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("eval_runs.id", ondelete="SET NULL"), nullable=True
    )
    # Settings tested without saving them — only the ones that differed from
    # the agent: {system_prompt?, model_preference?, tools?, max_steps?,
    # max_budget?}. Its case runs use them on a copy of the agent that is
    # never written (workers/tasks.py _execute_inner). None: the agent as saved.
    draft: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default=EvalStatus.DRAFT, server_default="draft")
    total_cases: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    completed_cases: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    passed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    failed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    avg_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_credits_used: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Judge calls on a platform key (not cached, not the user's own key): billed when it ends.
    judge_calls: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    started_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    completed_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())


class EvalCaseResult(Base):
    """Per-case outcome within an eval run."""
    __tablename__ = "eval_case_results"
    __table_args__ = (
        Index("idx_eval_case_results_run", "eval_run_id", "case_index"),
        Index("idx_eval_case_results_child_run", "run_id", postgresql_where="run_id IS NOT NULL"),
        Index("idx_eval_case_results_open", "eval_run_id", "status",
              postgresql_where="status IN ('pending', 'running')"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    eval_run_id: Mapped[str] = mapped_column(String, ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False)
    case_index: Mapped[int] = mapped_column(Integer, nullable=False)
    # Which run of the case this is, when each case runs more than once (0-based).
    attempt: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    run_id: Mapped[str | None] = mapped_column(String, ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    input: Mapped[str] = mapped_column(Text, nullable=False)
    output: Mapped[str | None] = mapped_column(Text, nullable=True)
    passed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    judge_reasoning: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Per-assertion detail: [{type, passed, score?, detail?}]
    assertions: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    # pending → running → success / error / timeout (scored) · cancelled
    status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # The case as it was when the eval started: {input, assertions, research?}.
    case_def: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    total_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
