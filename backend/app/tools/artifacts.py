"""create_artifact / update_artifact — an agent shows its result as a chart,
table, diagram, document or interactive HTML page (docs/features/artifacts.md).

The content is validated (app/core/artifacts.py) and every number in a chart
or table is checked against the run's evidence. The engine supplies the
current run's evidence (task, user messages, tool results, cited sources);
this tool adds the earlier turns of the same chat — their tool results and
the numbers of artifacts already checked — so "make that a bar chart" in a
follow-up turn is checked against where the numbers really came from.

The result tells the agent which numbers weren't found, so it can correct
them (or compute them with code_execute) in an update.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any, Callable

from sqlalchemy import func, select

from app.core import artifacts as A
from app.tools.base import Tool, ToolResult

logger = logging.getLogger(__name__)

MAX_ARTIFACTS_PER_RUN = 10
_PRIOR_RUNS = 20

_CONTENT_PROPS: dict[str, Any] = {
    "type": {"type": "string", "enum": list(A.TYPES),
             "description": "chart · table · diagram (Mermaid) · document (Markdown) · html (self-contained page)."},
    "title": {"type": "string", "maxLength": A.MAX_TITLE, "description": "Short, specific title."},
    "chart": {
        "type": "object",
        "description": "For type=chart.",
        "properties": {
            "kind": {"type": "string", "enum": list(A.CHART_KINDS)},
            "labels": {"type": "array", "items": {"type": "string"},
                       "description": "Categories or x values, in display order."},
            "series": {"type": "array", "items": {
                "type": "object",
                "properties": {"name": {"type": "string"},
                               "values": {"type": "array", "items": {"type": "number"},
                                          "description": "One number per label, as found in the sources."}},
                "required": ["name", "values"]}},
            "unit": {"type": "string", "description": "Unit of the values, e.g. %, USD, million VND."},
            "x_label": {"type": "string"},
            "y_label": {"type": "string"},
            "stacked": {"type": "boolean"},
        },
        "required": ["kind", "labels", "series"],
    },
    "table": {
        "type": "object",
        "description": "For type=table.",
        "properties": {
            "columns": {"type": "array", "items": {
                "type": "object",
                "properties": {"label": {"type": "string"},
                               "type": {"type": "string", "enum": list(A.COLUMN_TYPES)},
                               "unit": {"type": "string"}},
                "required": ["label"]}},
            "rows": {"type": "array", "items": {"type": "array", "items": {"type": "string"}},
                     "description": "One array of cell strings per row, same length as columns."},
        },
        "required": ["columns", "rows"],
    },
    "code": {"type": "string", "description": "For type=diagram: Mermaid source (flowchart, sequence, gantt, ...)."},
    "markdown": {"type": "string", "description": "For type=document."},
    "html": {"type": "string",
             "description": "For type=html: one self-contained page (inline CSS/JS). It runs isolated with no "
                            "network — no external scripts, fonts, images or API calls."},
    "sources": {"type": "array", "items": {"type": "string"},
                "description": "Ids of the sources the data came from, e.g. [\"S1\", \"S3\"]."},
}

CREATE_DESCRIPTION = (
    "Show a result as a visual artifact the user can view, download and ask you to change: a chart, a table, "
    "a diagram, a document, or an interactive HTML page. Use it when a visual makes the answer clearer — "
    "comparisons, trends, breakdowns, processes — not for short answers.\n"
    "Data accuracy: use only numbers that appear in this conversation or your tool results, copied exactly. "
    "Compute derived numbers (totals, averages, shares, growth) with code_execute first, then use its output. "
    "Every number is checked against this run's sources and the user sees which ones weren't found. "
    "Cite the sources the data came from.\n"
    "Give only the field for the chosen type (chart / table / code / markdown / html). "
    "To change an artifact made earlier (another chart kind, corrected values), use update_artifact instead of "
    "making a new one. Afterwards, mention the artifact briefly in your answer; don't repeat all its data."
)
UPDATE_DESCRIPTION = (
    "Change an artifact made earlier (in this run or an earlier turn of this chat) — e.g. switch the chart "
    "kind, fix values, add a series or a column. Give its artifact_id and the complete new content of the same "
    "type (it replaces the previous version; the history is kept). To show data as another type (a table as a "
    "chart), use create_artifact. The same data-accuracy rules as create_artifact apply.\n"
    "Earlier answers in this chat end with a platform note, [Already shown with this answer: …], listing the "
    "artifacts they made and their ids. Those are done — don't make them again unless asked, and never write "
    "such a note yourself."
)
CREATE_SCHEMA = {"type": "object", "properties": _CONTENT_PROPS, "required": ["type", "title"]}
UPDATE_SCHEMA = {
    "type": "object",
    "properties": {"artifact_id": {"type": "string", "description": "Id of the artifact to change."},
                   **_CONTENT_PROPS},
    "required": ["artifact_id", "type"],
}


def summary(artifact: Any) -> dict:
    return {"id": artifact.id, "root_id": artifact.root_id, "version": artifact.version,
            "type": artifact.type, "title": artifact.title}


def spec_numbers(artifact_type: str, spec: dict) -> list[float]:
    """The numbers a stored spec shows (for re-checking an earlier version)."""
    if artifact_type not in ("chart", "table"):
        return []
    try:
        return A.validate(artifact_type, {artifact_type: spec})[1]
    except A.ArtifactError:
        return []


def checked_numbers(artifact: Any) -> list[float]:
    """Numbers of an earlier artifact that its own data check found in its
    sources — those count as evidence for later versions; unverified ones don't."""
    missing = set((artifact.data_check or {}).get("missing") or [])
    return [v for v in spec_numbers(artifact.type, artifact.spec) if A._fmt(v) not in missing]


class _ArtifactTool(Tool):
    def __init__(self) -> None:
        super().__init__()
        self._agent_id: str | None = None
        self._evidence: Callable[[], tuple[list[str], list[dict]]] | None = None
        self._source_ids: Callable[[], set[str]] | None = None

    def set_artifact_context(
        self, *, agent_id: str, evidence: Callable[[], tuple[list[str], list[dict]]],
        source_ids: Callable[[], set[str]],
    ) -> None:
        self._agent_id = agent_id
        self._evidence = evidence
        self._source_ids = source_ids

    async def _prior_evidence(self, db: Any) -> tuple[list[str], list[dict], list[float]]:
        """Earlier turns of the chat this run belongs to: their tasks, tool
        calls and sources, plus the checked numbers of their artifacts."""
        from app.models.artifact import Artifact
        from app.models.chat import ChatMessage
        from app.models.run import Run

        session_id = (await db.execute(
            select(ChatMessage.session_id).where(ChatMessage.run_id == self._run_id).limit(1)
        )).scalar_one_or_none()
        if not session_id:
            return [], [], []
        run_ids = [r for (r,) in (await db.execute(
            select(ChatMessage.run_id).where(
                ChatMessage.session_id == session_id, ChatMessage.run_id.is_not(None),
                ChatMessage.run_id != self._run_id,
            ).order_by(ChatMessage.sequence.desc()).limit(_PRIOR_RUNS)
        )).all()]
        if not run_ids:
            return [], [], []
        runs = (await db.execute(
            select(Run.task, Run.steps, Run.sources).where(Run.id.in_(run_ids), Run.user_id == self._user_id)
            .order_by(Run.created_at)
        )).all()
        texts: list[str] = []
        calls: list[dict] = []
        for task, steps, sources in runs:
            texts.append(task or "")
            texts.extend(str(s.get("content") or "") for s in sources or [] if isinstance(s, dict))
            calls.extend(tool_calls(steps or []))
        prior = (await db.execute(
            select(Artifact).where(Artifact.run_id.in_(run_ids), Artifact.user_id == self._user_id)
        )).scalars().all()
        numbers = [v for a in prior for v in checked_numbers(a)]
        return texts, calls, numbers

    async def _save(self, args: dict, previous: Any | None) -> ToolResult:
        from app.core.database import AsyncSessionFactory
        from app.models.artifact import Artifact

        artifact_type = args.get("type") or (previous.type if previous else None)
        title_in = args.get("title") or (previous.title if previous else "")
        try:
            title = A.clean_text(title_in, A.MAX_TITLE, "title")
            spec, values, warnings = A.validate(artifact_type, args)
        except A.ArtifactError as exc:
            return ToolResult(content=f"Artifact not saved: {exc}. Fix it and call the tool again.", is_error=True)

        async with AsyncSessionFactory() as db:
            made = (await db.execute(
                select(func.count()).select_from(Artifact).where(Artifact.run_id == self._run_id)
            )).scalar_one()
            if made >= MAX_ARTIFACTS_PER_RUN:
                return ToolResult(content=f"Artifact not saved: at most {MAX_ARTIFACTS_PER_RUN} artifacts "
                                          "(versions included) per run.", is_error=True)
            check = None
            if values:
                texts, calls = self._evidence() if self._evidence else ([], [])
                prior_texts, prior_calls, prior_numbers = await self._prior_evidence(db)
                if previous is not None:
                    prior_numbers += checked_numbers(previous)
                pool = A.evidence_pool(prior_texts + texts, prior_calls + calls, prior_numbers)
                check = A.data_check(values, pool)
            known = self._source_ids() if self._source_ids else set()
            artifact = Artifact(
                id=str(uuid.uuid4()), user_id=self._user_id, agent_id=self._agent_id, run_id=self._run_id,
                type=artifact_type, title=title, spec=spec, data_check=check,
                warnings=warnings or None, sources=A.clean_sources(args.get("sources"), known) or None,
            )
            if previous is None:
                artifact.root_id = artifact.id
                artifact.version = 1
            else:
                artifact.root_id = previous.root_id
                artifact.version = (await db.execute(
                    select(func.max(Artifact.version)).where(Artifact.root_id == previous.root_id)
                )).scalar_one() + 1
            db.add(artifact)
            await db.commit()

        verb = "Created" if previous is None else f"Updated to version {artifact.version}:"
        lines = [f"{verb} {artifact_type} artifact '{title}' (artifact_id: {artifact.root_id}). It is shown to the user."]
        if check:
            if check["status"] == "verified":
                lines.append(f"Data check: all {check['checked']} values were found in this conversation's sources.")
            else:
                lines.append(
                    f"Data check: {check['checked'] - check['grounded']} of {check['checked']} values were NOT found "
                    f"in this conversation's sources: {', '.join(check['missing'])}. The user sees a warning on them. "
                    "If they are derived, compute them with code_execute from sourced numbers; if they are wrong, "
                    "correct them — then call update_artifact. If they come from your own knowledge, your answer "
                    "must say so plainly (e.g. \"from my general knowledge, not verified against a source\") and must "
                    "not attribute them to any organisation or publication."
                )
        lines.extend(f"Warning: {w}." for w in warnings)
        return ToolResult(content="\n".join(lines), metadata={"artifact": summary(artifact)})


def tool_calls(steps: list) -> list[dict]:
    """A run's tool calls, in order, as {name, input, result} — without the
    artifact tools (their content is what is being checked) and failed calls."""
    out = []
    for step in steps:
        for call in (step or {}).get("tool_calls") or []:
            if call.get("name") in ARTIFACT_TOOLS or call.get("is_error"):
                continue
            out.append({"name": call.get("name"), "input": call.get("input"),
                        "result": str(call.get("full_result") or call.get("result") or "")})
    return out


class CreateArtifactTool(_ArtifactTool):
    name = "create_artifact"
    description = CREATE_DESCRIPTION
    input_schema = CREATE_SCHEMA

    async def _run(self, **kwargs: Any) -> ToolResult:
        return await self._save(kwargs, None)


class UpdateArtifactTool(_ArtifactTool):
    name = "update_artifact"
    description = UPDATE_DESCRIPTION
    input_schema = UPDATE_SCHEMA

    async def _run(self, **kwargs: Any) -> ToolResult:
        from app.core.database import AsyncSessionFactory
        from app.models.artifact import Artifact

        artifact_id = str(kwargs.get("artifact_id") or "").strip()
        async with AsyncSessionFactory() as db:
            # Latest version of the artifact whose root (or any version) has this id —
            # only the user's own, made by this agent.
            root = (await db.execute(
                select(Artifact.root_id).where(Artifact.id == artifact_id, Artifact.user_id == self._user_id,
                                               Artifact.agent_id == self._agent_id)
            )).scalar_one_or_none()
            previous = None
            if root:
                previous = (await db.execute(
                    select(Artifact).where(Artifact.root_id == root).order_by(Artifact.version.desc()).limit(1)
                )).scalar_one_or_none()
        if previous is None:
            return ToolResult(content=f"No artifact with id '{artifact_id[:60]}' that you can change. "
                                      "Use create_artifact for a new one.", is_error=True)
        # An update keeps the type — a wrong id then fails loudly instead of
        # turning another artifact (say, a table just made) into a chart.
        if kwargs.get("type") and kwargs["type"] != previous.type:
            return ToolResult(
                content=f"Artifact {previous.root_id} is the {previous.type} '{previous.title}'; update_artifact keeps "
                        f"the type. Check the artifact_id; to show this as a {kwargs['type']}, use create_artifact.",
                is_error=True)
        return await self._save(kwargs, previous)


ARTIFACT_TOOLS = frozenset({CreateArtifactTool.name, UpdateArtifactTool.name})
