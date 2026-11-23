from sqlalchemy import Boolean, SmallInteger, String, Integer, Text, ForeignKey, DECIMAL, TIMESTAMP, Index, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
import uuid

from app.core.database import Base


class RunStatus:
    """Run status constants — single source of truth for all status strings."""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    ERROR = "error"
    TIMEOUT = "timeout"
    # Paused on a human approval: the engine state is snapshotted in
    # Run.resume_state, no worker is held, and credits stay reserved. A decision
    # (or expiry) re-enqueues the run, which continues from the snapshot.
    WAITING_APPROVAL = "waiting_approval"
    # Stopped by a person (POST /runs/{id}/cancel): before it started, while
    # it waited for an approval, or after the step it was on (core/run_cancel).
    CANCELLED = "cancelled"

    # Occupying a worker (or queued for one). Stale-run recovery and the
    # stuck-run reaper act on these only — never on a paused run.
    IN_PROGRESS = frozenset({PENDING, RUNNING})
    # Not finished yet: schedule overlap and "still in progress" checks use this.
    ACTIVE = frozenset({PENDING, RUNNING, WAITING_APPROVAL})
    # What the plan's limit of concurrent runs counts: runs that are being
    # worked on. A run waiting for a person holds no worker and is not counted
    # — or an agent that asks for approval, run on a schedule and left
    # unanswered, would lock every other run of the account out. How many runs
    # of one agent may wait at once is limited instead (MAX_WAITING_PER_AGENT).
    COUNTED = IN_PROGRESS
    TERMINAL = frozenset({SUCCESS, ERROR, TIMEOUT, CANCELLED})
    ALL = ACTIVE | TERMINAL

# Runs of one agent that may be waiting for a person's approval at the same
# time. A further run of that agent is refused until some are decided.
MAX_WAITING_PER_AGENT = 10


class Run(Base):
    __tablename__ = "runs"
    __table_args__ = (
        Index("idx_runs_agent", "agent_id", "created_at", postgresql_ops={"created_at": "DESC"}),
        Index("idx_runs_user", "user_id", "created_at", postgresql_ops={"created_at": "DESC"}),
        Index("idx_runs_user_created", "user_id", "created_at"),  # analytics aggregation
        Index(
            "idx_runs_status", "status",
            postgresql_where="status IN ('pending', 'running', 'waiting_approval')",
        ),
        Index(
            "idx_runs_user_status", "user_id", "status",
            postgresql_where="status IN ('pending', 'running', 'waiting_approval')",
        ),
        Index("idx_runs_schedule", "schedule_id", postgresql_where="schedule_id IS NOT NULL"),
        Index("idx_runs_model_used", "model_used"),
        Index("idx_runs_completed_at", "user_id", "completed_at", postgresql_where=text("completed_at IS NOT NULL")),
        Index("idx_runs_agent_rated", "agent_id", "user_id", "created_at", postgresql_where="rating IS NOT NULL"),
        # Agent-to-agent delegation tree (partial — top-level runs have NULL parent/root)
        Index("idx_runs_parent", "parent_run_id", postgresql_where="parent_run_id IS NOT NULL"),
        Index("idx_runs_batch", "batch_id", postgresql_where="batch_id IS NOT NULL"),
        Index("idx_runs_root", "root_run_id", "created_at", postgresql_where="root_run_id IS NOT NULL"),
        # A prompt's usage: its runs by version (docs/PROMPT_LIBRARY_PLAN.md §7.4).
        Index("idx_runs_prompt", "prompt_template_id", "created_at",
              postgresql_where="prompt_template_id IS NOT NULL"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    agent_id: Mapped[str] = mapped_column(String, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    task: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=RunStatus.PENDING, server_default="pending")
    result: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    steps: Mapped[list] = mapped_column(JSONB, default=list)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    total_cost: Mapped[float] = mapped_column(DECIMAL(10, 6), default=0, server_default="0")
    credits_used: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    model_used: Mapped[str | None] = mapped_column(String(50))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    timeout_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    started_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True))
    completed_at: Mapped[TIMESTAMP | None] = mapped_column(TIMESTAMP(timezone=True))
    schedule_id: Mapped[str | None] = mapped_column(String, ForeignKey("agent_schedules.id", ondelete="SET NULL"), nullable=True)
    # Agent-to-agent delegation tree. Top-level runs: parent/root NULL, depth 0.
    # A child sets parent_run_id=<caller>, root_run_id=<caller's root or caller>, depth=caller.depth+1.
    parent_run_id: Mapped[str | None] = mapped_column(String, ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    root_run_id: Mapped[str | None] = mapped_column(String, ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    depth: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0", nullable=False)
    debug_mode: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # A run of a multi-step agent (mode "pipeline"): {"steps": the steps it
    # started with, "current_step", "total_steps", "credits", "cost"} — the
    # last two total the runs its steps made (this run itself costs nothing).
    pipeline: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    # A run made by a step of such a run (its parent_run_id): the step's number.
    pipeline_step: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    # A run made for one item of a batch (workers/batch_runner.py).
    batch_id: Mapped[str | None] = mapped_column(String, ForeignKey("batch_runs.id", ondelete="SET NULL"), nullable=True)
    # "standard" (agent loop), "pipeline" (the agent's steps) or "research"
    # (Deep Research, app/core/research). research = {"depth": "quick"|"standard"|"deep", "include_kb": bool}.
    mode: Mapped[str] = mapped_column(String(20), default="standard", server_default="standard")
    research: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    attachments: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    # Knowledge sources the answer cites: [{id, title, filename, section,
    # kb_id, doc_id, snippet}] (see core/citations.public_view).
    sources: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    # Embedding / rerank calls made for this run: counts, tokens and estimated
    # USD cost. Paid by the platform — not part of total_cost or credits.
    retrieval_usage: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # Engine snapshot while status == WAITING_APPROVAL (see core/run_state.py).
    # Cleared when the run finishes.
    resume_state: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # The parsed answer of an agent with an output schema (result holds its JSON text).
    output: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # What the agent's guardrails found: [{check, direction, action, types, step}] — never the matched text.
    guardrail_events: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    # The guardrails its caller passed down (a sub-agent's run, a multi-step
    # agent's step): {"config", "tainted_by"} — it keeps at least these.
    guard_floor: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # Tools its agent has that this run couldn't use (an MCP server deleted, a
    # tool dropped, turned off or held back): the run went on without them.
    missing_tools: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    rating: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    # A widget visitor's thumbs up (1) / down (-1) on the answer. Shown to the
    # owner; never read by Auto-Optimize (a stranger mustn't steer the prompt).
    visitor_rating: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    # Why a run was rated down: {"reason": wrong | incomplete | ignored_instructions
    # | format | too_long | other, "comment": str}. Auto-Optimize reads it.
    feedback: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # Where the run came from when not the web app / REST API: "mcp" | "a2a".
    origin: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Who this run talks to, for memory about that person (core/memory.subject_key):
    # only a person signed in to the web app; NULL otherwise — then nothing is remembered.
    memory_subject: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # The Prompt Library prompt and version the agent's instructions came from
    # (NULL: its own). Set when the run starts.
    prompt_template_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("prompt_templates.id", ondelete="SET NULL"), nullable=True)
    prompt_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[TIMESTAMP] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
