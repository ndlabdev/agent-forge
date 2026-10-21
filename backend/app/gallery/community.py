"""Publishing your own agent or prompt to the Gallery (docs/MARKETPLACE_PLAN.md §5.6, MK4).

A listing is a fixed snapshot: editing the agent afterwards changes nothing
public until its next version is published. What it carries is the agent's
instructions, built-in tools, model and limits (and its steps' agents) — never
its memory, knowledge bases, secrets, or your custom and MCP tools (installers
are told those need their own). Everything shown or run is scanned
(gallery/review); a person reviews it unless it's clean and its publisher is
established.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets as _secrets
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.gallery import review
from app.models.agent import Agent
from app.models.listing import Listing, ListingKind, ListingStatus, ListingVersion, ReviewStatus
from app.models.user import User

_AGENT_FIELDS = ("system_prompt", "model_preference", "tools", "max_steps", "max_budget", "output_schema", "guardrails")


def _builtin(tools: list[str] | None) -> tuple[list[str], list[str]]:
    from app.tools.registry import ALL_TOOL_NAMES
    tools = tools or []
    return [t for t in tools if t in ALL_TOOL_NAMES], [t for t in tools if t not in ALL_TOOL_NAMES]


def _agent_fields(agent: Agent) -> tuple[dict[str, Any], list[str]]:
    data = {f: getattr(agent, f) for f in _AGENT_FIELDS}
    data["max_budget"] = float(data["max_budget"]) if data["max_budget"] is not None else 0.5
    data["tools"], own = _builtin(agent.tools)
    data["name"] = agent.name
    return {k: v for k, v in data.items() if v is not None}, own


async def snapshot_of_agent(db: AsyncSession, agent: Agent) -> tuple[str, dict[str, Any], list[str]]:
    """(kind, snapshot, the owner's own tools left out) — the AgentExport shape official listings use."""
    from app.core import agent_bundle
    if not agent.pipeline:
        fields, own = _agent_fields(agent)
        fields.pop("name", None)
        return ListingKind.AGENT, fields, own
    step_agents = await agent_bundle.load_step_agents(db, agent)
    if step_agents is None:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "STEPS_UNAVAILABLE", "message": "One of its steps' agents can't be used — fix its steps first"})
    keys = {a.id: f"step{i + 1}" for i, a in enumerate(step_agents)}
    own: list[str] = []
    carried = {}
    for a in step_agents:
        fields, left = _agent_fields(a)
        own += [t for t in left if t not in own]
        carried[keys[a.id]] = fields
    return ListingKind.MULTI_STEP, {"pipeline": agent_bundle.rewire(agent.pipeline, keys), "step_agents": carried}, own


async def snapshot_of_prompt(db: AsyncSession, template_id: str) -> dict[str, Any]:
    from app.models.prompt_template import PromptTemplate, PromptTemplateVersion
    template = await db.get(PromptTemplate, template_id)
    version = (await db.execute(select(PromptTemplateVersion).where(
        PromptTemplateVersion.template_id == template_id,
        PromptTemplateVersion.version == template.current_version))).scalar_one()
    return {"content": version.content, "variables": list(version.variables or []), "tags": list(template.tags or [])}


def _hash(snapshot: dict, requirements: dict) -> str:
    return hashlib.sha256(json.dumps({"snapshot": snapshot, "requirements": requirements, "evals": []},
                                     sort_keys=True, default=str).encode()).hexdigest()


def _slug(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "listing"
    return f"{base}-{_secrets.token_hex(3)}"


async def approved_count(db: AsyncSession, user_id: str) -> int:
    return (await db.execute(select(func.count()).select_from(Listing).where(
        Listing.owner_user_id == user_id, Listing.source == "community",
        Listing.status == ListingStatus.PUBLISHED))).scalar_one()


async def prepare(db: AsyncSession, user: User, *, agent: Agent | None, prompt_id: str | None,
                  meta: dict[str, Any], run_llm: bool = True) -> dict[str, Any]:
    """Everything a submission would make public, and what the scans say."""
    if agent is not None:
        kind, snapshot, own_tools = await snapshot_of_agent(db, agent)
    else:
        kind, snapshot, own_tools = ListingKind.PROMPT, await snapshot_of_prompt(db, prompt_id), []
    requirements: dict[str, Any] = {}
    if own_tools:
        requirements["note"] = ("Uses tools of its publisher's own that aren't included: "
                                + ", ".join(own_tools) + ". You'd connect your own.")[:500]
    texts = review.texts_of(meta, snapshot, kind)
    report = review.scan(texts)
    report["llm"] = (await review.llm_review(texts, db)) if run_llm else {"status": "skipped", "reasons": []}
    report["left_out_tools"] = own_tools
    return {"kind": kind, "snapshot": snapshot, "requirements": requirements, "report": report,
            "blocking": review.blocking(report), "flags": review.flags(report)}


async def submit(db: AsyncSession, user: User, *, agent: Agent | None, prompt_id: str | None,
                 org_id: str | None, meta: dict[str, Any], changelog: str | None) -> tuple[Listing, ListingVersion]:
    """Create the listing (or its next version). Published at once only when it's
    clean and the publisher has AUTO_AFTER approved listings; otherwise pending."""
    prepared = await prepare(db, user, agent=agent, prompt_id=prompt_id, meta=meta)
    if prepared["blocking"]:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {
            "code": "SECRETS_IN_LISTING", "message": prepared["blocking"][0], "problems": prepared["blocking"]})

    source_filter = (Listing.source_agent_id == agent.id) if agent is not None else (Listing.source_prompt_id == prompt_id)
    listing = (await db.execute(select(Listing).where(
        Listing.source == "community", source_filter,
        Listing.status.notin_([ListingStatus.REMOVED])))).scalar_one_or_none()
    auto = (not prepared["flags"]) and await approved_count(db, user.id) >= review.AUTO_AFTER

    if listing is None:
        listing = Listing(slug=_slug(meta["name"]), kind=prepared["kind"], source="community",
                          status=ListingStatus.PUBLISHED if auto else ListingStatus.IN_REVIEW,
                          owner_user_id=user.id, owner_org_id=org_id,
                          source_agent_id=agent.id if agent is not None else None,
                          source_prompt_id=prompt_id, current_version=0)
        db.add(listing)
    elif listing.owner_user_id != user.id and not org_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "NOT_YOURS", "message": "Someone else publishes this one"})
    elif listing.status == ListingStatus.HIDDEN:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "LISTING_HIDDEN", "message": "It's hidden while a report is reviewed — wait for the review"})
    listing.name, listing.summary = meta["name"], meta["summary"]
    listing.description, listing.category = meta.get("description"), meta["category"]
    listing.icon = meta.get("icon") or listing.icon or "i-lucide-bot"
    await db.flush()

    last = (await db.execute(select(func.max(ListingVersion.version)).where(
        ListingVersion.listing_id == listing.id))).scalar_one() or 0
    version = ListingVersion(
        listing_id=listing.id, version=last + 1, snapshot=prepared["snapshot"],
        requirements=prepared["requirements"], evals=[], content_hash=_hash(prepared["snapshot"], prepared["requirements"]),
        changelog=changelog, scan_report=prepared["report"],
        review_status=ReviewStatus.PUBLISHED if auto else ReviewStatus.PENDING,
    )
    db.add(version)
    if auto:
        listing.current_version = version.version
        if listing.status == ListingStatus.REJECTED:
            listing.status = ListingStatus.PUBLISHED
    elif listing.status == ListingStatus.REJECTED:
        listing.status = ListingStatus.IN_REVIEW
    await db.flush()
    if auto and last:
        from app.gallery.updates import notify_installers
        await notify_installers(db, listing, version.version, changelog)
    await db.commit()
    return listing, version
