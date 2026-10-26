"""Deep Research — a run mode (runs.mode = "research") that turns a question
into a cited report. See docs/features/deep-research.md."""

from __future__ import annotations

import asyncio
import logging
import re
import unicodedata
from typing import Any, Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.research.pipeline import ResearchError, ResearchPipeline
from app.core.research.profiles import DEPTHS, allowed_depths, credit_cost, profile

__all__ = ["DEPTHS", "ResearchError", "allowed_depths", "credit_cost", "execute", "profile"]

logger = logging.getLogger(__name__)


def _filename(title: str) -> str:
    folded = unicodedata.normalize("NFKD", title.replace("đ", "d").replace("Đ", "D"))
    words = re.findall(r"[a-z0-9]+", folded.encode("ascii", "ignore").decode().lower())[:8]
    return ("-".join(words) or "research-report")[:70] + ".md"


async def execute(
    *,
    agent: Any,
    run: Any,
    model: str,
    user_api_key: str | None,
    db: AsyncSession,
    emit: Callable[[str, dict], Awaitable[None]] | None = None,
    history: list[dict] | None = None,
):
    """Run Deep Research for *run* and return an EngineResult. *history* is
    the chat conversation a research turn continues."""
    from app.core import run_cancel
    from app.core.engine import EngineResult
    from app.core.research.llm import build
    from app.core.org_scope import usable_kbs_of
    from app.utils.storage import save_generated_file

    settings = get_settings()
    options = run.research or {}
    depth = profile(options.get("depth"))
    kb_ids: list[str] = []
    if options.get("include_kb", True):
        kb_ids = [
            row[0] for row in (
                await db.execute(usable_kbs_of(agent))
            ).all()
        ]

    from app.core.research import planner
    plan = None
    if options.get("plan"):
        # Validated at run creation; validated again — the stored JSON is
        # what's run, and the depth's price assumes its limits.
        plan = planner.validate_plan(options["plan"], depth)
    pipeline = ResearchPipeline(
        question=run.task, depth=depth, llm=build(model, user_api_key), kb_ids=kb_ids, emit=emit,
        max_seconds=settings.RESEARCH_MAX_SECONDS, plan=plan,
        context=planner.conversation_context(history), answers=planner.clean_answers(options.get("answers")),
        stopped=lambda: run_cancel.requested(run.id, getattr(run, "parent_run_id", None)),
    )
    from app.core.metrics import research_duration_seconds, research_pages_total, research_runs_total
    try:
        # The pipeline shortens itself as the deadline nears; this is the backstop.
        result = await asyncio.wait_for(pipeline.run(), timeout=settings.RESEARCH_MAX_SECONDS + 180)
    except ResearchError:
        research_runs_total.labels(depth=depth.name, outcome="no_sources").inc()
        raise
    except TimeoutError:
        research_runs_total.labels(depth=depth.name, outcome="timeout").inc()
        raise
    except Exception:
        research_runs_total.labels(depth=depth.name, outcome="error").inc()
        raise
    finally:
        useful = len({n.source_id for n in pipeline.notes if n.source_id in {s.id for s in pipeline.registry.all() if s.url}})
        research_pages_total.labels(outcome="useful").inc(useful)
        research_pages_total.labels(outcome="irrelevant").inc(max(0, pipeline.pages_read - useful))
        research_pages_total.labels(outcome="failed").inc(pipeline.pages_failed)
    research_runs_total.labels(depth=depth.name, outcome="ok").inc()
    research_duration_seconds.labels(depth=depth.name).observe(result.stats["seconds"])

    attachments = []
    try:
        attachments.append(await save_generated_file(
            run.user_id, run.id, _filename(result.title), result.report.encode("utf-8"), "text/markdown",
        ))
    except Exception:
        logger.warning("research_report_save_failed run=%s", run.id, exc_info=True)

    logger.info("research_done run=%s depth=%s stats=%s", run.id, depth.name,
                {k: v for k, v in result.stats.items() if k != "usage"})
    return EngineResult(
        result=result.report,
        steps=result.steps,
        total_tokens=result.total_tokens,
        total_cost=result.total_cost,
        model_used=model,
        attachments=attachments,
        sources=result.sources,
    )
