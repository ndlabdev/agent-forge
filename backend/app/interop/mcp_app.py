"""MCP Apps (SEP-1865, extension io.modelcontextprotocol/ui): an agent's
artifacts — charts, tables, diagrams, documents, HTML pages — shown inside
the MCP client's conversation (Claude, ChatGPT, VS Code…), not just text.

- One UI resource, `ui://agentforge/artifacts`: a self-contained page
  (mcp_app.html) the host renders in its sandboxed iframe.
- Tools of agents that can make artifacts link to it (`_meta.ui.resourceUri`).
- A tool result carries the run's artifacts twice: a short summary in
  `structuredContent` (and as text — what the model reads, and the fallback
  for hosts without MCP Apps), and the full content in `_meta` (for the view
  only, so the model's context doesn't pay for chart data or HTML).

The view gets data only from the host (postMessage); it makes no network
requests except loading the Mermaid bundle from the frontend's /vendor/,
which is declared in the resource's CSP so hosts allow exactly that origin.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from markdown_it import MarkdownIt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings

URI = "ui://agentforge/artifacts"
MIME_TYPE = "text/html;profile=mcp-app"
META_KEY = "io.agentforge/artifacts"  # result _meta key with the full artifacts (view only)
ARTIFACT_TOOLS = ("create_artifact", "update_artifact")

# Agent-written Markdown → HTML for the view: raw HTML is escaped (html=False),
# links are validated (no javascript:/data:), images are off (no beacons).
_md = MarkdownIt("commonmark", {"html": False, "linkify": False, "typographer": False}).enable("table").disable("image")


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}" if parts.scheme and parts.netloc else ""


def ui_meta() -> dict:
    frontend = _origin(get_settings().FRONTEND_URL)
    # The only origin the view loads from: the self-hosted Mermaid bundle.
    return {"csp": {"resourceDomains": [frontend]} if frontend else {}, "prefersBorder": True}


def tool_meta() -> dict:
    # `ui/resourceUri` is the older key some hosts still read.
    return {"ui": {"resourceUri": URI}, "ui/resourceUri": URI}


def can_make_artifacts(agent: Any) -> bool:
    return any(t in (agent.tools or []) for t in ARTIFACT_TOOLS)


@lru_cache(maxsize=1)
def _template() -> str:
    return (Path(__file__).with_name("mcp_app.html")).read_text(encoding="utf-8")


def html() -> str:
    config = {"mermaidUrl": f"{_origin(get_settings().FRONTEND_URL)}/vendor/mermaid/mermaid.min.js"}
    # JSON inside <script>: no "</script>" breakout.
    blob = json.dumps(config).replace("<", "\\u003c").replace(">", "\\u003e")
    return _template().replace("__AGENTFORGE_CONFIG__", blob)


def resource() -> dict:
    return {"uri": URI, "name": "AgentForge artifacts", "mimeType": MIME_TYPE,
            "description": "Charts, tables, diagrams, documents and pages made by AgentForge agents.",
            "_meta": {"ui": ui_meta()}}


def resource_contents() -> dict:
    return {"contents": [{"uri": URI, "mimeType": MIME_TYPE, "text": html(), "_meta": {"ui": ui_meta()}}]}


async def run_artifacts(db: AsyncSession, run_id: str, user_id: str) -> list[dict]:
    """Artifacts a run made or updated — the newest version of each, as made
    in this run — with document Markdown pre-rendered to safe HTML."""
    from app.models.artifact import Artifact

    rows = (await db.execute(
        select(Artifact).where(Artifact.run_id == run_id, Artifact.user_id == user_id)
        .order_by(Artifact.created_at)
    )).scalars().all()
    latest: dict[str, Any] = {}
    for a in rows:
        if a.root_id not in latest or a.version > latest[a.root_id].version:
            latest[a.root_id] = a
    out = []
    for a in latest.values():
        spec = dict(a.spec or {})
        if a.type == "document":
            spec["html"] = _md.render(spec.get("markdown") or "")
        out.append({"id": a.root_id, "version": a.version, "type": a.type, "title": a.title, "spec": spec,
                    "data_check": a.data_check, "warnings": a.warnings or [], "sources": a.sources or []})
    return out


def summary(artifacts: list[dict]) -> list[dict]:
    """What the model sees: no content, just what was shown and how it checked."""
    out = []
    for a in artifacts:
        item = {"id": a["id"], "type": a["type"], "title": a["title"], "version": a["version"]}
        check = a.get("data_check")
        if check and check.get("status") != "no_numbers":
            item["data_check"] = {k: check[k] for k in ("status", "checked", "grounded")}
            if check.get("missing"):
                item["data_check"]["missing"] = check["missing"]
        out.append(item)
    return out


def summary_text(artifacts: list[dict], run_url: str) -> str:
    lines = []
    for a in summary(artifacts):
        check = a.get("data_check")
        note = ""
        if check:
            note = (f" — data check: all {check['checked']} values found in the sources" if check["status"] == "verified"
                    else f" — data check: {check['checked'] - check['grounded']} of {check['checked']} values NOT found "
                         f"in the sources ({', '.join(check.get('missing', []))})")
        lines.append(f"- {a['type']} '{a['title']}'{note}")
    return ("Artifacts shown with this answer (view them in the app, or at " + run_url + "):\n" + "\n".join(lines)) if lines else ""
