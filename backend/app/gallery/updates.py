"""Updates to installed Gallery listings (docs/MARKETPLACE_PLAN.md MK3).

A listing's new version never changes anyone's agent by itself. Its
installers are told; each one sees what would change — and what they changed
themselves since installing — and chooses. Updating a single-step agent keeps
its current settings as an agent version first (restorable from History); a
multi-step agent gets the new version as a new copy instead. A prompt gets it
as a draft in the installer's Prompt Library (offer_prompt_updates): they
compare it with their live version and release it — or not.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.listing import Listing, ListingInstall, ListingKind, ListingStatus, ListingVersion
from app.models.notification import Notification

# What an update changes on a single-step agent, from the listing's snapshot.
# Its name, description, guardrails and knowledge bases stay as the owner has them.
UPDATED_FIELDS = ("system_prompt", "model_preference", "tools", "max_steps", "max_budget", "output_schema")


def _pending_filter(user_id: str):
    return and_(
        ListingInstall.user_id == user_id,
        ListingInstall.agent_id.is_not(None),
        ListingInstall.version < Listing.current_version,
        Listing.status == ListingStatus.PUBLISHED,
        (ListingInstall.dismissed_version.is_(None)) | (ListingInstall.dismissed_version < Listing.current_version),
    )


async def pending(db: AsyncSession, user_id: str, agent_id: str | None = None) -> list[dict[str, Any]]:
    """The installs of *user_id* with a newer version waiting (one agent's, with *agent_id*)."""
    query = (
        select(ListingInstall, Listing, Agent.name)
        .join(Listing, Listing.id == ListingInstall.listing_id)
        .join(Agent, and_(Agent.id == ListingInstall.agent_id, Agent.is_active.is_(True)))
        .where(_pending_filter(user_id))
        .order_by(ListingInstall.created_at.desc())
        .limit(50)
    )
    if agent_id:
        query = query.where(ListingInstall.agent_id == agent_id)
    rows = (await db.execute(query)).all()
    return [{
        "install_id": install.id, "agent_id": install.agent_id, "agent_name": name,
        "listing": {"slug": listing.slug, "name": listing.name, "kind": listing.kind, "icon": listing.icon},
        "from_version": install.version, "to_version": listing.current_version,
        "in_place": listing.kind == ListingKind.AGENT,
    } for install, listing, name in rows]


async def own_install(db: AsyncSession, install_id: str, user_id: str) -> tuple[ListingInstall, Listing]:
    from fastapi import HTTPException, status
    row = (await db.execute(
        select(ListingInstall, Listing).join(Listing, Listing.id == ListingInstall.listing_id)
        .where(ListingInstall.id == install_id, ListingInstall.user_id == user_id)
    )).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "INSTALL_NOT_FOUND", "message": "Not one of your installs"})
    return row[0], row[1]


async def _version(db: AsyncSession, listing_id: str, version: int) -> ListingVersion | None:
    return (await db.execute(select(ListingVersion).where(
        ListingVersion.listing_id == listing_id, ListingVersion.version == version))).scalar_one_or_none()


def _agent_view(snapshot: dict) -> dict[str, Any]:
    return {
        "system_prompt": snapshot.get("system_prompt", ""),
        "model_preference": snapshot.get("model_preference", "auto"),
        "tools": snapshot.get("tools") or [],
        "max_steps": snapshot.get("max_steps", 10),
        "max_budget": float(snapshot.get("max_budget", 0.5)),
        "output_schema": snapshot.get("output_schema"),
        "steps": [s.get("name") or s.get("agent_id") for s in snapshot.get("pipeline") or []] or None,
    }


async def diff(db: AsyncSession, install: ListingInstall, listing: Listing) -> dict[str, Any]:
    """What the update changes, and what the installer changed since installing."""
    from app.core.agent_history import same
    old = await _version(db, listing.id, install.version)
    new = await _version(db, listing.id, listing.current_version)
    if old is None or new is None:
        from fastapi import HTTPException, status
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "VERSION_MISSING", "message": "That version is gone"})
    changelogs = (await db.execute(
        select(ListingVersion.version, ListingVersion.changelog).where(
            ListingVersion.listing_id == listing.id, ListingVersion.version > install.version,
            ListingVersion.version <= listing.current_version).order_by(ListingVersion.version)
    )).all()
    before, after = _agent_view(old.snapshot), _agent_view(new.snapshot)
    yours: list[str] = []
    agent = await db.get(Agent, install.agent_id) if install.agent_id else None
    if agent is not None and listing.kind == ListingKind.AGENT:
        # The installer's own edits: where the agent no longer matches what was installed.
        for field in ("system_prompt", "model_preference", "max_steps", "max_budget", "output_schema"):
            if not same(getattr(agent, field), before[field]):
                yours.append(field)
        if sorted(t for t in agent.tools or [] if t in before["tools"]) != sorted(agent.tools or []):
            yours.append("tools")
    return {
        "from_version": install.version, "to_version": listing.current_version,
        "in_place": listing.kind == ListingKind.AGENT,
        "changelog": [{"version": v, "changelog": c} for v, c in changelogs],
        "before": before, "after": after,
        "changed": [f for f in before if not same(before[f], after[f])],
        "tests": {"before": len(old.evals or []), "after": len(new.evals or []),
                  "changed": (old.evals or []) != (new.evals or [])},
        "your_changes": yours,
    }


async def apply(db: AsyncSession, install: ListingInstall, listing: Listing, user) -> dict[str, Any]:
    """Update a single-step agent to the listing's current version. Its current
    settings are kept as an agent version first; the tools it gets are those the
    account can use; it keeps asking before what it asked before, and asks before
    every new tool that acts outside."""
    from fastapi import HTTPException, status

    from app.api.v1.gallery import _default_asks, _plan_for, _tool_status, _tools_of
    from app.core import agent_history
    from app.api.deps import get_owned_agent
    from app.core.agent_access import Access
    from app.core.marketplace_safety import available_tools, split_tools
    from app.models.eval import EvalSuite

    if listing.kind != ListingKind.AGENT:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "INSTALL_NEW_COPY",
            "message": "A multi-step agent or a prompt updates as a new copy: install the new version from the Gallery"})
    agent = await get_owned_agent(install.agent_id, user.id, db, need=Access.MANAGE)
    new = await _version(db, listing.id, listing.current_version)
    old = await _version(db, listing.id, install.version)
    if new is None:
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "VERSION_MISSING", "message": "That version is gone"})

    await agent_history.lock(db, agent)
    plan = await _plan_for(db, user, agent.org_id)
    all_tools = _tools_of(listing, new)
    states = {t["name"]: t["status"] for t in _tool_status(all_tools, await available_tools(user.id, agent.org_id), plan)}
    kept, _ = split_tools(all_tools, {t for t, s in states.items() if s == "ok"})

    # Asking: what the owner asked before (for the tools still there), plus what
    # the new version adds that acts outside — never less safe than before.
    was_asked = set((agent.approval_config or {}).get("tools") or []) if (agent.approval_config or {}).get("enabled") else set()
    added = set(kept) - set(_tools_of(listing, old) if old else [])
    asked = [t for t in kept if t in was_asked or (t in added and t in _default_asks(listing, new, all_tools))]

    snapshot = new.snapshot
    values = {
        "system_prompt": snapshot.get("system_prompt", agent.system_prompt),
        "model_preference": snapshot.get("model_preference", "auto"),
        "tools": kept,
        "max_steps": snapshot.get("max_steps", agent.max_steps),
        "max_budget": snapshot.get("max_budget", agent.max_budget),
        "output_schema": snapshot.get("output_schema"),
    }
    if agent_history.changed(agent, values):
        await agent_history.keep_current(db, agent)
        saved_version = agent.version - 1
    else:
        saved_version = None
    for field, value in values.items():
        setattr(agent, field, value)
    agent.approval_config = {"enabled": True, "tools": asked,
                             "timeout_seconds": (agent.approval_config or {}).get("timeout_seconds") or 3600} if asked else None

    tests_updated = False
    if new.evals:
        suite = (await db.execute(select(EvalSuite).where(
            EvalSuite.agent_id == agent.id, EvalSuite.name.like("% — Gallery tests")))).scalars().first()
        if suite is not None and (old is None or old.evals != new.evals):
            from app.schemas.eval import EvalSuiteCreate
            cases = EvalSuiteCreate(name=suite.name, cases=new.evals).cases
            suite.cases = [c.model_dump() for c in cases]
            suite.revision = (suite.revision or 1) + 1
            suite.description = f"From the Gallery: {listing.name}, version {new.version}."
            tests_updated = True

    install.version = new.version
    from app.utils.activity import record_activity
    await record_activity(db, org_id=agent.org_id, actor_id=user.id, event_type="agent.updated", target_type="agent",
                          target_id=agent.id, target_name=agent.name,
                          summary=f"updated agent {agent.name} to version {new.version} of {listing.name} from the Gallery",
                          metadata={"version": agent.version, "via": "gallery", "listing": listing.name})
    await db.commit()
    await db.refresh(agent)
    return {"agent": agent, "saved_version": saved_version, "tests_updated": tests_updated,
            "left_out": [t for t, s in states.items() if s != "ok"], "asks_before": asked}


async def offer_prompt_updates(db: AsyncSession, listing: Listing) -> int:
    """A prompt listing's current version, for each install of an older one:
    a draft in the installer's prompt (never released — their agents don't
    change), and a notification. Skipped when the prompt is gone, turned off or
    no longer theirs; when it already has that text (the install just catches
    up); and, until a later sync, when it has its maximum of open drafts.
    docs/PROMPT_LIBRARY_PLAN.md PL5. The caller commits. Returns drafts made."""
    from html import escape

    from sqlalchemy import func

    from app.api.v1.prompt_templates import MAX_DRAFTS
    from app.models.prompt_template import PromptTemplate, PromptTemplateVersion
    from app.schemas.prompt_template import PromptTemplateCreate
    from app.services.prompt_render import content_hash, estimate_tokens
    from app.services.prompt_resolver import DISCARDED, DRAFT

    if listing.kind != ListingKind.PROMPT or listing.status != ListingStatus.PUBLISHED:
        return 0
    new = await _version(db, listing.id, listing.current_version)
    if new is None:
        return 0
    rows = (await db.execute(
        select(ListingInstall, PromptTemplate)
        .join(PromptTemplate, PromptTemplate.id == ListingInstall.prompt_template_id)
        .where(ListingInstall.listing_id == listing.id, ListingInstall.version < new.version,
               PromptTemplate.is_active.is_(True), PromptTemplate.org_id.is_(None),
               PromptTemplate.user_id == ListingInstall.user_id)
        .with_for_update(of=PromptTemplate)
    )).all()
    if not rows:
        return 0
    spec = PromptTemplateCreate.model_validate({"name": listing.name[:200] or "x", **new.snapshot})
    variables = [v.model_dump() for v in spec.variables]
    digest = content_hash(spec.content, variables)
    made = 0
    for install, template in rows:
        has_it = (await db.execute(select(PromptTemplateVersion.id).where(
            PromptTemplateVersion.template_id == template.id, PromptTemplateVersion.content_hash == digest,
            PromptTemplateVersion.status != DISCARDED).limit(1))).scalar_one_or_none()
        if has_it:
            install.version = new.version
            continue
        drafts = (await db.execute(select(func.count()).select_from(PromptTemplateVersion).where(
            PromptTemplateVersion.template_id == template.id, PromptTemplateVersion.status == DRAFT))).scalar_one()
        if drafts >= MAX_DRAFTS:
            continue  # offered again at a later sync, once they release or discard one
        newest = (await db.execute(select(func.max(PromptTemplateVersion.version)).where(
            PromptTemplateVersion.template_id == template.id))).scalar_one() or 0
        db.add(PromptTemplateVersion(
            template_id=template.id, version=newest + 1, content=spec.content, variables=variables,
            estimated_tokens=estimate_tokens(spec.content), content_hash=digest, status=DRAFT,
            changelog=f"From the Gallery ({listing.slug} v{new.version}): {new.changelog or 'a new version'}"[:500],
            created_by=None))
        template.updated_at = func.now()
        install.version = new.version
        db.add(Notification(
            user_id=install.user_id, event="gallery_update",
            title=f"Update for your prompt {escape(template.name[:80])}: {escape(listing.name[:60])} version {new.version}"[:200],
            body=(f"It's draft v{newest + 1} in your Prompt Library — compare it with your live version and release "
                  "it when you're ready. Nothing changed for your agents.")[:500]))
        made += 1
    return made


async def notify_installers(db: AsyncSession, listing: Listing, version: int, changelog: str | None) -> int:
    """Tell everyone with an agent from an older version of *listing* (in-app);
    a prompt's installers get the new version as a draft (offer_prompt_updates)."""
    if listing.kind == ListingKind.PROMPT:
        return await offer_prompt_updates(db, listing)
    rows = (await db.execute(
        select(ListingInstall.user_id, ListingInstall.agent_id, Agent.name)
        .join(Agent, and_(Agent.id == ListingInstall.agent_id, Agent.is_active.is_(True)))
        .where(ListingInstall.listing_id == listing.id, ListingInstall.version < version)
    )).all()
    from html import escape
    for user_id, agent_id, name in rows:
        db.add(Notification(
            user_id=user_id, agent_id=agent_id, event="gallery_update",
            title=f"Update for {escape(name[:80])}: {escape(listing.name[:60])} version {version}"[:200],
            body=(changelog or "A new version is in the Gallery. Review what changes before you update.")[:500],
        ))
    return len(rows)
