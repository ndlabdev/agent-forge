"""What one run works with (RunContext, fixed once the run is set up) and what it
carries from one step to the next (RunState — also what a pause on an approval
saves, see approval.snapshot, and a resume restores)."""
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import guardrails, memory
from app.core.citations import SourceRegistry
from app.core.rag_usage import RagUsage
from app.core.run_state import load_messages
from app.models.agent import Agent
from app.models.run import Run
from app.tools.base import Tool

Emit = Callable[[str, dict], Awaitable[None]]


@dataclass(slots=True)
class RunState:
    """Changes as the run goes."""
    effective_system: str = ""
    past_context: str = ""
    messages: list[dict] = field(default_factory=list)
    steps: list[dict[str, Any]] = field(default_factory=list)
    generated_attachments: list[dict[str, Any]] = field(default_factory=list)
    total_tokens: int = 0
    total_cost: float = 0.0
    tool_call_count: int = 0
    last_text: str = ""
    last_citations: list[str] = field(default_factory=list)
    # Structured output: repairs asked for so far, and the parsed answer once it matched.
    repairs: int = 0
    structured_value: Any = None
    # Off for the rest of the run once a snapshot can't be taken — it then waits inline.
    can_suspend: bool = False

    def restore(self, saved: dict[str, Any]) -> None:
        """Continue from a pause (what approval.snapshot saved)."""
        self.effective_system = saved["effective_system"]
        self.past_context = saved.get("past_context") or ""
        self.messages = load_messages(saved["messages"])
        self.steps = list(saved["steps"])
        self.generated_attachments = list(saved["generated_attachments"])
        self.total_tokens = int(saved["total_tokens"])
        self.total_cost = float(saved["total_cost"])
        self.tool_call_count = int(saved["tool_call_count"])
        self.last_text = saved.get("last_text") or ""
        self.last_citations = list(saved.get("last_citations") or [])
        self.repairs = int(saved.get("repairs") or 0)


@dataclass(slots=True)
class ToolSet:
    """The tools a run has (tool_setup.build_toolset) and what they share."""
    tools: list[Tool]
    tool_map: dict[str, Tool]
    # The run's own tools as loaded: a resumed run is given exactly these again.
    snapshot_tool_names: list[str]
    # Delegation to other agents: the collaborators it may call (None: no delegation).
    delegate_info: dict[str, Any] | None
    # Remembering the person the run talks to (None: it doesn't).
    person_memory: memory.PersonMemory | None
    kb_ids: list[str]
    # Knowledge sources found during the run, and their citation ids.
    registry: SourceRegistry
    # Embedding / rerank calls made for the run (platform cost, not billed).
    retrieval_usage: RagUsage


@dataclass(slots=True)
class RunContext:
    """What a run works with, fixed once it is set up."""
    agent: Agent
    run: Run
    db: AsyncSession
    model: str
    adapter: Any
    toolset: ToolSet
    # Sends a streaming event; never raises (a failure is logged).
    emit: Emit
    # Someone follows the run (the caller gave an emit).
    followed: bool
    user_api_key: str | None
    dry_run_tools: bool
    max_steps: int
    max_budget: float
    output_schema: dict | None
    native_schema: dict | None
    guard_config: dict | None
    guard: guardrails.RunGuard | None
    # Recalled for the run, recorded on its first step.
    memories: list = field(default_factory=list)
    examples_used: list = field(default_factory=list)
    retrieval: list[dict] = field(default_factory=list)
    # max_budget is what the payer's credits cover, not the agent's own limit.
    budget_by_credits: bool = False

    def stream(self) -> Emit | None:
        """Where the answer's tokens stream to: nowhere when guardrails rewrite
        the answer (PII would be on screen before it's masked)."""
        return self.emit if self.followed and not (self.guard is not None and self.guard.changes_answer) else None
