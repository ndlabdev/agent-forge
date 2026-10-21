"""The official Gallery listings as the public pages show them → frontend JSON.

The /templates pages are prerendered with no API to call, so they read this
file (docs/MARKETPLACE_PLAN.md MK2). Run after editing a listing:

    cd backend
    python -m scripts.export_gallery

tests/test_gallery_content.py fails while the file is out of date.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.gallery.content import OfficialListing, load_official

OUT = Path(__file__).resolve().parents[2] / "frontend" / "app" / "utils" / "gallery-official.json"


def _tools(item: OfficialListing) -> list[str]:
    if item.agent is None:
        return []
    seen = dict.fromkeys(item.agent.get("tools") or [])
    for step_agent in (item.agent.get("step_agents") or {}).values():
        seen.update(dict.fromkeys(step_agent.get("tools") or []))
    return list(seen)


def _steps(item: OfficialListing) -> list[dict] | None:
    if not item.agent or not item.agent.get("pipeline"):
        return None
    agents = item.agent.get("step_agents") or {}
    return [{"name": s.get("name") or agents.get(s.get("agent_id"), {}).get("name"),
             "agent": agents.get(s.get("agent_id"), {}).get("name"),
             "tools": agents.get(s.get("agent_id"), {}).get("tools") or []}
            for s in item.agent["pipeline"]]


def public_view(item: OfficialListing) -> dict:
    from app.core.marketplace_safety import safe_approval_config
    tools = _tools(item)
    asked = (safe_approval_config(tools, {"enabled": True, "tools": (item.agent or {}).get("ask_before") or []})
             or {}).get("tools", [])
    return {
        "slug": item.slug,
        "kind": item.kind,
        "name": item.name,
        "summary": item.summary,
        "description": item.description,
        "category": item.category,
        "icon": item.icon,
        "tools": tools,
        "asks_before": asked,
        "needs_plan": "pro" if "browser" in tools else None,
        "steps": _steps(item),
        "requirements": item.requirements.model_dump(exclude_none=True, exclude_defaults=True),
        "tests": len(item.evals),
        "tested": item.tested.model_dump(mode="json") if item.tested else None,
        "example": item.example.model_dump(mode="json", exclude_none=True) if item.example else None,
    }


def build() -> list[dict]:
    load_official.cache_clear()
    return [public_view(item) for item in load_official()]


def render() -> str:
    return json.dumps(build(), indent=1, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OUT.write_text(render(), encoding="utf-8")
    print(f"wrote {OUT} ({len(build())} listings)")
