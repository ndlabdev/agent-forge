"""deep_research — an agent commissions a Deep Research report mid-task.

The report is produced by a child run (mode = "research") executed inline,
like delegate_to_agent: it reserves its own credits (model credits × the
depth multiplier), enforces the plan's allowed depths, appears in the run
tree, and keeps its full report and .md file. The calling agent gets the
report's summary and source list — not the whole report, which would flood
its context — with the sources registered in its own citation registry, so
its final answer can cite them as [S#] like any other source.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Awaitable, Callable

from sqlalchemy import func, select

from app.tools.base import Tool, ToolResult

logger = logging.getLogger(__name__)

# Per root run: research is the most expensive thing an agent can start.
MAX_RESEARCH_PER_TREE = 2
_MAX_SUMMARY_CHARS = 5_000
_MARKER = re.compile(r"\[(S\d{1,4}(?:\s*,\s*S\d{1,4})*)\]")


def _summary_section(report: str) -> str:
    """The report's first section (the summary) — everything between the
    first and second '## ' headings."""
    parts = re.split(r"^## .*$", report, flags=re.M)
    return (parts[1] if len(parts) > 2 else report).strip()


class DeepResearchTool(Tool):
    name = "deep_research"
    description = (
        "Commission a Deep Research report: searches the web (and this agent's knowledge bases), reads "
        "many sources and returns a cited summary. Slow (1-5+ minutes) and costly — use only for "
        "questions that need several up-to-date sources, not for facts you can answer directly. "
        "Cite the returned sources as [S#] in your answer."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "question": {
                "type": "string",
                "maxLength": 2000,
                "description": "The research question, specific and self-contained (who, what, where, when).",
            },
            "depth": {
                "type": "string",
                "enum": ["quick", "standard", "deep"],
                "description": "quick (default, ~1 min) · standard (gap-filling round) · deep (most thorough).",
            },
        },
        "required": ["question"],
    }

    def __init__(self) -> None:
        super().__init__()
        from app.config import get_settings
        # The child run is waited for inline: its whole deadline plus headroom.
        self.timeout_seconds = get_settings().RESEARCH_MAX_SECONDS + 240
        self._agent_id: str | None = None
        self._root_run_id: str | None = None
        self._depth = 0
        self._registry = None
        self._emit: Callable[[str, dict], Awaitable[None]] | None = None

    def set_research_context(
        self, *, agent_id: str, root_run_id: str | None, depth: int, registry: Any,
        emit: Callable[[str, dict], Awaitable[None]] | None = None,
    ) -> None:
        self._agent_id = agent_id
        self._root_run_id = root_run_id
        self._depth = depth
        self._registry = registry
        self._emit = emit

    async def _run(self, question: str = "", depth: str = "quick", **_: Any) -> ToolResult:
        from app.core.citations import SourceRegistry
        from app.core.collaboration import MAX_DELEGATION_DEPTH
        from app.core.database import AsyncSessionFactory
        from app.models.run import Run, RunStatus

        question = " ".join((question or "").split())
        if not question:
            return ToolResult(content="deep_research needs a non-empty 'question'.", is_error=True)
        if depth not in ("quick", "standard", "deep"):
            depth = "quick"
        if not (self._run_id and self._user_id and self._agent_id):
            return ToolResult(content="deep_research is unavailable outside a run.", is_error=True)
        if self._depth >= MAX_DELEGATION_DEPTH:
            return ToolResult(content="Research can't be started this deep in a run tree.", is_error=True)

        root = self._root_run_id or self._run_id
        async with AsyncSessionFactory() as db:
            started = (
                await db.execute(
                    select(func.count()).select_from(Run).where(Run.root_run_id == root, Run.mode == "research")
                )
            ).scalar_one()
            if started >= MAX_RESEARCH_PER_TREE:
                return ToolResult(
                    content=(f"Research limit reached ({MAX_RESEARCH_PER_TREE} per task). "
                             "Answer from the research you already have."),
                    is_error=True,
                )
            child = Run(
                agent_id=self._agent_id, user_id=self._user_id, task=question, status=RunStatus.PENDING,
                parent_run_id=self._run_id, root_run_id=root, depth=self._depth + 1,
                mode="research", research={"depth": depth, "include_kb": True},
            )
            db.add(child)
            await db.commit()
            child_id = child.id

        await self._notify("child_run_start", {"child_run_id": child_id, "agent_name": "Deep research",
                                               "depth": self._depth + 1, "task": question[:200]})
        # Inline, with its own session, credits and plan checks (see delegate).
        from app.workers.tasks.agent_run import _execute
        try:
            await _execute(child_id)
        except Exception as exc:  # a failed child must not crash the caller
            logger.warning("deep_research_exec_error child=%s err=%s", child_id, type(exc).__name__)

        async with AsyncSessionFactory() as db:
            child = (await db.execute(select(Run).where(Run.id == child_id))).scalar_one_or_none()
            status = child.status if child else None
            report, error = (child.result or "", child.error_message or "") if child else ("", "")
            sources, credits = (child.sources or [], child.credits_used or 0) if child else ([], 0)

        await self._notify("child_run_done", {"child_run_id": child_id, "agent_name": "Deep research",
                                              "status": status or "error", "credits_used": credits})
        if status != RunStatus.SUCCESS:
            return ToolResult(
                content=f"Research did not complete ({status or 'error'}). {error[:400]}",
                is_error=True, metadata={"child_run_id": child_id},
            )

        # The child's sources join this run's registry under this run's ids.
        registry = self._registry if self._registry is not None else SourceRegistry()
        mapping: dict[str, str] = {}
        for src in sources:
            key = src.get("url") or f"kb:{src.get('doc_id')}:{src.get('title')}"
            mine = registry.add_web(src.get("url") or "", src.get("title") or "", src.get("snippet") or "", key=key)
            if not src.get("url"):  # a knowledge-base source: not a link
                mine.url, mine.kb_id, mine.doc_id = None, src.get("kb_id"), src.get("doc_id")
            mapping[src["id"]] = mine.id

        def remap(m: re.Match) -> str:
            ids = [mapping[i.strip()] for i in m.group(1).split(",") if i.strip() in mapping]
            return f"[{', '.join(ids)}]" if ids else ""

        title = report.splitlines()[0].lstrip("# ").strip() if report else question
        summary = _MARKER.sub(remap, _summary_section(report))[:_MAX_SUMMARY_CHARS]
        listing = "\n".join(
            f"- [{mapping[s['id']]}] {s.get('title', '')}" + (f" — {s['url']}" if s.get("url") else "")
            for s in sources if s.get("id") in mapping
        )
        return ToolResult(
            content=(
                f"Research report: {title}\n(full report with every section is on research run {child_id})\n\n"
                f"SUMMARY:\n{summary}\n\nSOURCES (cite as [S#]):\n{listing}"
            ),
            metadata={"child_run_id": child_id},
        )

    async def _notify(self, event: str, data: dict) -> None:
        if self._emit:
            try:
                await self._emit(event, data)
            except Exception:
                logger.debug("deep_research_emit_failed", exc_info=True)
