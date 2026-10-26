"""Prompt Library — reusable system-prompt templates with immutable versioning."""

from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_active_org, get_current_user
from app.core import org_scope
from app.models.agent import Agent
from app.models.org_member import OrgMember
from app.core.database import get_db
from app.core.rate_limit import (
    prompt_create_rate_limit,
    prompt_render_rate_limit,
    prompt_version_rate_limit,
)
from app.models.prompt_template import PromptTemplate, PromptTemplateVersion
from app.models.user import User
from app.utils.activity import record_activity
from app.utils.audit import record_audit
from app.schemas.prompt_template import (
    PromptRenderRequest,
    PromptTemplateCreate,
    PromptTemplateUpdate,
    PromptVersionCreate,
)
from app.schemas.responses import (
    PromptReleaseResponse,
    PromptTestListResponse,
    PromptTestStartResponse,
    PromptUsageResponse,
    PromptRenderResponse,
    PromptTemplateDetailResponse,
    PromptTemplateListResponse,
    PromptTemplateResponse,
    PromptVersionListResponse,
    PromptVersionResponse,
)
from app.services.prompt_resolver import DISCARDED, DRAFT, RELEASED
from app.services.prompt_render import (
    PromptRenderError,
    content_hash,
    estimate_tokens,
    render_prompt,
)

logger = logging.getLogger(__name__)
router = APIRouter()

LIST_LIMIT = 100
# Agents the usage tab names (the rest are counted).
USAGE_AGENTS = 200
# Agents whose tests one "Test" starts at most.
TEST_AGENTS = 50
# Open drafts one prompt may have at once.
MAX_DRAFTS = 3
# Agents whose managers hear of a release (the rest still change; they see it in the app).
RELEASE_NOTIFY_AGENTS = 200


async def visible_templates(db: AsyncSession, user: User):
    """Templates the person sees (core/org_scope): their own personal ones and
    their organization's — not one of an organization they left, even if they
    made it (docs/ORG_PLAN.md §7.4 C)."""
    org_data = await get_active_org(user, db)
    return org_scope.visible(PromptTemplate, user.id, org_data[1].id if org_data else None)


async def _require_manage(db: AsyncSession, user: User, template: PromptTemplate) -> None:
    """Changing it: yours; an organization's, its owner or an admin — everyone in it uses it."""
    if not await org_scope.can_manage(db, user.id, template):
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "ORG_ADMIN_REQUIRED",
            "message": "Only the organization's owner or an admin changes its prompts — you can use them"})


async def _get_template_or_404(
    template_id: str, user: User, db: AsyncSession, manage: bool = False,
) -> PromptTemplate:
    row = await db.execute(
        select(PromptTemplate).where(
            PromptTemplate.id == template_id,
            await visible_templates(db, user),
        )
    )
    template = row.scalar_one_or_none()
    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PROMPT_NOT_FOUND", "message": "Prompt template not found"},
        )
    if manage:
        await _require_manage(db, user, template)
    return template


async def _managed_orgs(db: AsyncSession, user_id: str, org_ids: set[str]) -> set[str]:
    """Of *org_ids*, those where the person is the owner or an admin."""
    if not org_ids:
        return set()
    return set((await db.execute(select(OrgMember.org_id).where(
        OrgMember.user_id == user_id, OrgMember.org_id.in_(org_ids),
        OrgMember.role.in_(org_scope.MANAGERS)))).scalars().all())


async def _get_version(
    template_id: str, version: int | None, db: AsyncSession,
) -> PromptTemplateVersion:
    """Resolve a specific version or the template's current_version."""
    query = select(PromptTemplateVersion).where(
        PromptTemplateVersion.template_id == template_id,
    )
    if version is not None:
        query = query.where(PromptTemplateVersion.version == version)
    else:
        query = query.order_by(PromptTemplateVersion.version.desc())
    query = query.limit(1)

    row = (await db.execute(query)).scalar_one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PROMPT_VERSION_NOT_FOUND", "message": "Version not found"},
        )
    return row


def _refuse_secrets(content: str, variables: list[dict]) -> None:
    """422 when a key or token is pasted into the prompt (or a variable's
    default): everyone who uses the prompt would send it to the model."""
    from app.core.guardrails import find_pii
    text = "\n".join([content, *[str(v.get("default") or "") for v in variables]])
    if find_pii(text, ("secret",)):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {
            "code": "SECRET_IN_PROMPT",
            "message": "This looks like an API key, token or private key. Keep it in Secrets "
                       "and let a tool use it — never in a prompt"})


async def check_agent_link(
    db: AsyncSession, user: User, agent, template_id: str, pinned: int | None, values: dict | None,
) -> None:
    """Refuse a link the agent's runs couldn't use (they would stop): a prompt
    *user* doesn't see (404), or not of the agent's scope (core/org_scope.
    usable_prompts), a pinned version that isn't released, values that don't
    render it (422). docs/PROMPT_LIBRARY_PLAN.md §7.2."""
    row = (await db.execute(
        select(PromptTemplate.name, PromptTemplate.current_version,
               org_scope.usable_prompts(agent.user_id, agent.org_id).label("usable"))
        .where(PromptTemplate.id == template_id, PromptTemplate.is_active.is_(True),
               await visible_templates(db, user))
    )).one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {
            "code": "PROMPT_NOT_FOUND", "message": "Prompt template not accessible"})
    if not row.usable:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {
            "code": "PROMPT_OUT_OF_SCOPE",
            "message": "An organization's agent uses its organization's prompts; a personal agent, "
                       "its owner's own or those of an organization they're in"})
    version = pinned if pinned is not None else row.current_version
    from app.services.prompt_resolver import released_version
    found = await released_version(db, template_id, version)
    if found is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {
            "code": "PROMPT_VERSION_NOT_RELEASED", "message": f"Version {version} of “{row.name}” isn't released"})
    try:
        render_prompt(found[0], found[1], values or {})
    except PromptRenderError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {
            "code": "PROMPT_VARIABLES_INVALID", "message": exc.message, "variable": exc.variable}) from exc


async def _detail_payload(template: PromptTemplate, db: AsyncSession, user: User) -> dict:
    current = await _get_version(template.id, template.current_version, db)
    return {
        **{c.name: getattr(template, c.name) for c in PromptTemplate.__table__.columns},
        "can_manage": await org_scope.can_manage(db, user.id, template),
        "current": {c.name: getattr(current, c.name) for c in PromptTemplateVersion.__table__.columns},
    }


# ── Templates ────────────────────────────────────────────────


@router.get("", summary="List prompt templates", response_model=PromptTemplateListResponse)
async def list_templates(
    category: str | None = Query(None, max_length=50),
    search: str | None = Query(None, max_length=200),
    scope: Literal["all", "mine", "org"] = Query("all", description="mine: your personal prompts; org: your organization's"),
    sort: Literal["updated", "used", "name"] = Query("updated"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    from datetime import datetime, timedelta, timezone

    from app.models.organization import Organization
    from app.models.run import Run
    since = datetime.now(timezone.utc) - timedelta(days=30)
    P, V = PromptTemplate, PromptTemplateVersion
    # Per prompt (the list is capped, and each count uses an index on the prompt).
    drafts = (select(func.count()).select_from(V)
              .where(V.template_id == P.id, V.status == DRAFT).scalar_subquery())
    used_by = (select(func.count()).select_from(Agent)
               .where(Agent.prompt_template_id == P.id, Agent.is_active.is_(True)).scalar_subquery())
    runs_30d = (select(func.count()).select_from(Run)
                .where(Run.prompt_template_id == P.id, Run.created_at >= since).scalar_subquery())
    live_vars = (select(V.variables).where(V.template_id == P.id, V.version == P.current_version)
                 .limit(1).scalar_subquery())
    query = (
        select(P, Organization.name, drafts.label("drafts"), used_by.label("used_by"),
               runs_30d.label("runs_30d"), live_vars.label("live_vars"))
        .outerjoin(Organization, Organization.id == P.org_id)
        .where(await visible_templates(db, current_user), P.is_active.is_(True))
        .limit(LIST_LIMIT)
    )
    if scope == "mine":
        query = query.where(P.org_id.is_(None))
    elif scope == "org":
        query = query.where(P.org_id.is_not(None))
    query = query.order_by(*{
        "updated": [P.updated_at.desc()],
        "used": [runs_30d.desc(), used_by.desc(), P.updated_at.desc()],
        "name": [func.lower(P.name)],
    }[sort])
    if category:
        query = query.where(P.category == category)
    if search:
        from app.utils.query_helpers import escape_like
        pattern = f"%{escape_like(search)}%"
        query = query.where(or_(P.name.ilike(pattern), P.description.ilike(pattern)))

    rows = (await db.execute(query)).all()
    managed = await _managed_orgs(db, current_user.id, {r[0].org_id for r in rows if r[0].org_id})
    return {
        "status": "success",
        "data": [
            {**{c.name: getattr(t, c.name) for c in P.__table__.columns},
             "can_manage": t.org_id in managed if t.org_id else t.user_id == current_user.id,
             "org_name": org_name, "drafts": n_drafts, "used_by": n_used, "runs_30d": n_runs,
             "live_variables": [v.get("name") for v in (variables or []) if v.get("name")]}
            for t, org_name, n_drafts, n_used, n_runs, variables in rows
        ],
    }


@router.get("/{template_id}/usage", summary="Agents that use a prompt, and its runs by version (30 days)",
            response_model=PromptUsageResponse)
async def prompt_usage(
    template_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Agents linked to it that you may use (by name), how many others; runs of
    the last 30 days by version and by day (counts only)."""
    from datetime import datetime, timedelta, timezone

    from app.core.agent_access import Access, accessible_agents
    from app.models.run import Run
    from app.services import prompt_links
    await _get_template_or_404(template_id, current_user, db)
    since = datetime.now(timezone.utc) - timedelta(days=30)
    failed = Run.status.in_(["error", "timeout"])

    linked_total = (await db.execute(
        select(func.count()).select_from(Agent).where(prompt_links.linked(template_id)))).scalar_one()
    agents = (await db.execute(
        select(Agent.id, Agent.name, Agent.prompt_version_pinned, Agent.org_id)
        .where(prompt_links.linked(template_id), accessible_agents(current_user.id, Access.USE))
        .order_by(func.lower(Agent.name)).limit(USAGE_AGENTS))).all()
    ids = [a.id for a in agents]
    manage = set((await db.execute(select(Agent.id).where(
        Agent.id.in_(ids), accessible_agents(current_user.id, Access.MANAGE))))
        .scalars().all()) if ids else set()
    per_agent = {r.agent_id: (r.runs, r.errors) for r in (await db.execute(
        select(Run.agent_id, func.count().label("runs"), func.count().filter(failed).label("errors"))
        .where(Run.prompt_template_id == template_id, Run.created_at >= since, Run.agent_id.in_(ids))
        .group_by(Run.agent_id))).all()} if ids else {}
    by_version = (await db.execute(
        select(Run.prompt_version, func.count().label("runs"), func.count().filter(failed).label("errors"))
        .where(Run.prompt_template_id == template_id, Run.created_at >= since)
        .group_by(Run.prompt_version).order_by(Run.prompt_version.desc()))).all()
    day = func.date_trunc("day", Run.created_at)
    daily = (await db.execute(
        select(day.label("day"), Run.prompt_version, func.count().label("runs"))
        .where(Run.prompt_template_id == template_id, Run.created_at >= since)
        .group_by(day, Run.prompt_version).order_by(day))).all()
    return {"status": "success", "data": {
        "agents": [{"id": a.id, "name": a.name, "pinned_version": a.prompt_version_pinned,
                    "runs_30d": per_agent.get(a.id, (0, 0))[0], "errors_30d": per_agent.get(a.id, (0, 0))[1],
                    "can_manage": a.id in manage, "organization": a.org_id is not None} for a in agents],
        "others": max(0, linked_total - len(agents)),
        "by_version": [{"version": r.prompt_version, "runs": r.runs, "errors": r.errors} for r in by_version],
        "daily": [{"day": r.day.date().isoformat(), "version": r.prompt_version, "runs": r.runs} for r in daily],
    }}


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Create a prompt template (auto-creates v1)",
    response_model=PromptTemplateDetailResponse,
)
async def create_template(
    body: PromptTemplateCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(prompt_create_rate_limit),
) -> dict:
    # Yours unless an owner or admin gives it to the organization (never by
    # which organization happens to be selected).
    org_id = None
    if body.share_with_org:
        org_data = await get_active_org(current_user, db)
        if not org_data or not await org_scope.can_share_with_org(db, current_user.id, org_data[1].id):
            raise HTTPException(status.HTTP_403_FORBIDDEN, {
                "code": "ORG_ADMIN_REQUIRED", "message": "Only the organization's owner or an admin adds prompts to it"})
        org_id = org_data[1].id
    name_clash = (
        await db.execute(
            select(PromptTemplate.id).where(
                PromptTemplate.name == body.name,
                await visible_templates(db, current_user),
            ).limit(1)
        )
    ).scalar_one_or_none()
    if name_clash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "PROMPT_NAME_EXISTS", "message": "A prompt with this name already exists"},
        )

    template = PromptTemplate(
        user_id=current_user.id,
        org_id=org_id,
        name=body.name,
        description=body.description,
        category=body.category,
        icon=body.icon,
        tags=body.tags,
        current_version=1,
    )
    variables = [v.model_dump() for v in body.variables]
    _refuse_secrets(body.content, variables)
    version = PromptTemplateVersion(
        template_id=None,  # set after flush
        version=1,
        content=body.content,
        variables=variables,
        estimated_tokens=estimate_tokens(body.content),
        content_hash=content_hash(body.content, variables),
        changelog=body.changelog,
        created_by=current_user.id,
    )
    db.add(template)
    await db.flush()  # populate template.id
    version.template_id = template.id
    db.add(version)
    await db.commit()
    await db.refresh(template)
    await db.refresh(version)

    logger.info(
        "prompt_created user=%s template=%s org=%s",
        current_user.id, template.id, org_id,
    )
    return {"status": "success", "data": await _detail_payload(template, db, current_user)}


@router.get(
    "/{template_id}",
    summary="Get template detail with active version",
    response_model=PromptTemplateDetailResponse,
)
async def get_template(
    template_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    template = await _get_template_or_404(template_id, current_user, db)
    return {"status": "success", "data": await _detail_payload(template, db, current_user)}


@router.patch(
    "/{template_id}",
    summary="Update template metadata (content goes through new version)",
    response_model=PromptTemplateResponse,
)
async def update_template(
    template_id: str,
    body: PromptTemplateUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # SELECT ... FOR UPDATE so two concurrent PATCH calls serialise. Without
    # the lock, A and B read the same snapshot then each writes its own
    # subset of fields — whichever commits second silently overwrites the
    # other's changes (e.g. A sets tags, B sets icon → A's tags wins/lost
    # depending on order). The lock makes the second waiter read post-A.
    locked = (
        await db.execute(
            select(PromptTemplate)
            .where(
                PromptTemplate.id == template_id,
                await visible_templates(db, current_user),
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if not locked:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PROMPT_NOT_FOUND", "message": "Prompt template not found"},
        )
    template = locked
    await _require_manage(db, current_user, template)

    if body.name is not None and body.name != template.name:
        clash = (
            await db.execute(
                select(PromptTemplate.id).where(
                    PromptTemplate.name == body.name,
                    PromptTemplate.id != template_id,
                    await visible_templates(db, current_user),
                ).limit(1)
            )
        ).scalar_one_or_none()
        if clash:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "PROMPT_NAME_EXISTS", "message": "A prompt with this name already exists"},
            )
        template.name = body.name

    for field in ("description", "category", "icon", "is_active"):
        val = getattr(body, field)
        if val is not None:
            setattr(template, field, val)
    if body.tags is not None:
        template.tags = body.tags

    await db.commit()
    await db.refresh(template)

    return {
        "status": "success",
        "data": {c.name: getattr(template, c.name) for c in PromptTemplate.__table__.columns},
    }


@router.delete(
    "/{template_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a prompt template (cascade versions)",
)
async def delete_template(
    template_id: str,
    request: Request,
    detach: bool = Query(False, description="Agents using it get its text as their own instructions first"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    template = await _get_template_or_404(template_id, current_user, db, manage=True)
    # Agents using it would otherwise quietly fall back to whatever text they
    # had before they were linked: refuse, or detach them (they keep its text).
    from app.services import prompt_links
    in_use = (await db.execute(
        select(func.count()).select_from(Agent).where(prompt_links.linked(template_id)))).scalar_one()
    if in_use and not detach:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "PROMPT_IN_USE", "agents": in_use,
            "message": f"{in_use} agent{'s use' if in_use > 1 else ' uses'} this prompt. Deleting it from its "
                       "page gives them its text as their own instructions, so they keep working"})
    if in_use > prompt_links.MAX_DETACH:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "PROMPT_IN_USE", "agents": in_use,
            "message": f"More than {prompt_links.MAX_DETACH} agents use this prompt; turn it off instead"})
    detached = await prompt_links.detach_all_for_delete(db, template, current_user.id) if in_use else 0
    await record_audit(
        db, current_user.id, "prompt.deleted", request=request,
        details=f"template_id={template_id} name={template.name!r} detached={detached}",
    )
    await record_activity(
        db, org_id=template.org_id, actor_id=current_user.id, event_type="prompt.deleted", target_type="prompt",
        target_id=template_id, target_name=template.name, summary=f"deleted prompt {template.name}",
        metadata={"detached": detached} if detached else None)
    await db.delete(template)
    await db.commit()
    # Cached version texts of a deleted prompt are never read again (the
    # resolver checks the prompt in the database first); drop them anyway.
    from app.core.response_cache import cache_invalidate
    await cache_invalidate(f"prompt:content:{template_id}:*")
    logger.info("prompt_deleted user=%s template=%s detached=%d", current_user.id, template_id, detached)


# ── Versions ─────────────────────────────────────────────────


@router.get(
    "/{template_id}/versions",
    summary="List versions (no content body)",
    response_model=PromptVersionListResponse,
)
async def list_versions(
    template_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _get_template_or_404(template_id, current_user, db)
    rows = (
        await db.execute(
            select(PromptTemplateVersion)
            .where(PromptTemplateVersion.template_id == template_id, PromptTemplateVersion.status != DISCARDED)
            .order_by(PromptTemplateVersion.version.desc())
            .limit(100)
        )
    ).scalars().all()
    return {
        "status": "success",
        "data": [
            {
                "id": v.id,
                "version": v.version,
                "status": v.status,
                "estimated_tokens": v.estimated_tokens,
                "changelog": v.changelog,
                "created_by": v.created_by,
                "created_at": v.created_at,
            }
            for v in rows
        ],
    }


@router.get(
    "/{template_id}/versions/{version}",
    summary="Get a specific version body",
    response_model=PromptVersionResponse,
)
async def get_version(
    template_id: str,
    version: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _get_template_or_404(template_id, current_user, db)
    v = await _get_version(template_id, version, db)
    return {
        "status": "success",
        "data": {c.name: getattr(v, c.name) for c in PromptTemplateVersion.__table__.columns},
    }


async def _lock_managed(template_id: str, user: User, db: AsyncSession) -> PromptTemplate:
    """The template, row-locked (versions and releases of one prompt happen
    one at a time), if *user* manages it."""
    locked = (await db.execute(
        select(PromptTemplate)
        .where(PromptTemplate.id == template_id, await visible_templates(db, user))
        .with_for_update()
    )).scalar_one_or_none()
    if not locked:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PROMPT_NOT_FOUND", "message": "Prompt template not found"},
        )
    await _require_manage(db, user, locked)
    return locked


def _version_data(v: PromptTemplateVersion) -> dict:
    return {c.name: getattr(v, c.name) for c in PromptTemplateVersion.__table__.columns}


@router.post(
    "/{template_id}/versions",
    status_code=status.HTTP_201_CREATED,
    summary="Create a new version — released (live) at once, or a draft",
    response_model=PromptVersionResponse,
)
async def create_version(
    template_id: str,
    body: PromptVersionCreate,
    request: Request,
    force: bool = Query(False, description="Release even if agents that follow it would stop"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(prompt_version_rate_limit),
) -> dict:
    locked = await _lock_managed(template_id, current_user, db)

    variables = [v.model_dump() for v in body.variables]
    _refuse_secrets(body.content, variables)
    digest = content_hash(body.content, variables)
    # Nothing changed: the same text and variables as a version it has. Going
    # back to an earlier one is releasing it, not a copy of it.
    same = (await db.execute(
        select(PromptTemplateVersion.version, PromptTemplateVersion.status).where(
            PromptTemplateVersion.template_id == template_id, PromptTemplateVersion.content_hash == digest,
            PromptTemplateVersion.status != DISCARDED)
        .order_by(PromptTemplateVersion.version.desc()).limit(1)
    )).one_or_none()
    if same is not None:
        hint = ("it's the live version" if same.version == locked.current_version
                else f"release v{same.version} instead" if same.status == RELEASED
                else f"it's the draft v{same.version}")
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "DUPLICATE_CONTENT", "version": same.version,
            "message": f"Same text and variables as v{same.version} — {hint}"})
    if not body.release:
        drafts = (await db.execute(select(func.count()).select_from(PromptTemplateVersion).where(
            PromptTemplateVersion.template_id == template_id, PromptTemplateVersion.status == DRAFT))).scalar_one()
        if drafts >= MAX_DRAFTS:
            raise HTTPException(status.HTTP_409_CONFLICT, {
                "code": "TOO_MANY_DRAFTS",
                "message": f"This prompt has {drafts} drafts — release or delete one first"})

    # Numbers follow the newest version, not the live one (an older one may be live).
    newest = (await db.execute(select(func.max(PromptTemplateVersion.version)).where(
        PromptTemplateVersion.template_id == template_id))).scalar_one() or 0
    next_version = newest + 1
    new_version = PromptTemplateVersion(
        template_id=template_id,
        version=next_version,
        content=body.content,
        variables=variables,
        estimated_tokens=estimate_tokens(body.content),
        content_hash=digest,
        changelog=body.changelog,
        status=RELEASED if body.release else DRAFT,
        created_by=current_user.id,
    )
    db.add(new_version)
    locked.updated_at = func.now()  # a new draft counts as a change in the list
    previous = locked.current_version
    if body.release:
        if not force:
            await _refuse_if_agents_stop(db, template_id, body.content, variables)
        locked.current_version = next_version
        await _after_release(db, request, current_user, locked, previous, next_version)

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        msg = str(exc.orig) if exc.orig else str(exc)
        if "uq_prompt_versions_template_version" in msg:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "VERSION_RACE", "message": "Concurrent version bump, please retry"},
            ) from exc
        raise

    await db.refresh(new_version)
    logger.info(
        "prompt_version_created user=%s template=%s version=%s release=%s",
        current_user.id, template_id, next_version, body.release,
    )
    return {"status": "success", "data": _version_data(new_version)}


@router.post(
    "/{template_id}/versions/{version}/release",
    summary="Make a version live (an earlier one: roll back)",
    response_model=PromptReleaseResponse,
)
async def release_version(
    template_id: str,
    version: int,
    request: Request,
    force: bool = Query(False, description="Release even if agents that follow it would stop"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(prompt_version_rate_limit),
) -> dict:
    locked = await _lock_managed(template_id, current_user, db)
    row = await _get_version(template_id, version, db)
    if row.status == DISCARDED:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "PROMPT_VERSION_NOT_FOUND", "message": "Version not found"})
    previous = locked.current_version
    if version == previous:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "ALREADY_LIVE", "message": f"v{version} is already the live version"})
    if not force:
        await _refuse_if_agents_stop(db, template_id, row.content, row.variables)
    row.status = RELEASED
    locked.current_version = version
    told = await _after_release(db, request, current_user, locked, previous, version)
    await db.commit()
    logger.info("prompt_released user=%s template=%s from=%s to=%s", current_user.id, template_id, previous, version)
    return {"status": "success", "data": {"version": version, "previous_version": previous, "agents_told": told}}


@router.delete(
    "/{template_id}/versions/{version}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a draft (a released version stays: agents may be pinned to it)",
)
async def delete_draft(
    template_id: str,
    version: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    locked = await _lock_managed(template_id, current_user, db)
    row = await _get_version(template_id, version, db)
    if row.status == DISCARDED:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "PROMPT_VERSION_NOT_FOUND", "message": "Version not found"})
    if row.status != DRAFT or version == locked.current_version:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "VERSION_RELEASED", "message": "A released version is kept — agents may be pinned to it"})
    # Kept as "discarded", out of sight: its number is never given again (an
    # eval of it, a link to it, still mean this text).
    row.status = DISCARDED
    await db.commit()
    logger.info("prompt_draft_deleted user=%s template=%s version=%s", current_user.id, template_id, version)


# ── Test a version before releasing it (docs/PROMPT_LIBRARY_PLAN.md §7.5) ──


@router.post("/{template_id}/versions/{version}/test", summary="Run each following agent's tests with this version",
             response_model=PromptTestStartResponse)
async def test_version(
    template_id: str,
    version: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """For every agent that follows the live version, that you manage, and
    that has tests: its latest suite runs with this version's text (rendered
    with the agent's values) in place of the prompt — nothing is saved. Each
    case is a paid run, checked like any eval (plan, credits, one at a time)."""
    from app.api.v1.eval_harness import start_eval
    from app.core.agent_access import Access, accessible_agents
    from app.models.eval import EvalSuite
    from app.services import prompt_links
    await _get_template_or_404(template_id, current_user, db, manage=True)
    row = await _get_version(template_id, version, db)
    if row.status == DISCARDED:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "PROMPT_VERSION_NOT_FOUND", "message": "Version not found"})
    following = (await db.execute(
        select(Agent.id, Agent.name, Agent.prompt_template_values)
        .where(prompt_links.linked(template_id), Agent.prompt_version_pinned.is_(None))
        .order_by(func.lower(Agent.name)).limit(TEST_AGENTS))).all()
    ids = [a.id for a in following]
    mine = set((await db.execute(select(Agent.id).where(
        Agent.id.in_(ids), accessible_agents(current_user.id, Access.MANAGE))))
        .scalars().all()) if ids else set()
    suites: dict[str, EvalSuite] = {}
    for suite in (await db.execute(select(EvalSuite).where(EvalSuite.agent_id.in_(mine))
                                   .order_by(EvalSuite.updated_at.desc()))).scalars():
        if suite.cases and suite.agent_id not in suites:
            suites[suite.agent_id] = suite
    results = []
    for a in following:
        item = {"agent_id": a.id, "name": a.name, "status": "", "eval_run_id": None, "message": None}
        if a.id not in mine:
            item.update(status="not_yours", message="You don't manage this agent; its tests weren't run")
        elif a.id not in suites:
            item.update(status="no_tests", message="No tests yet — add some in its Evals tab")
        else:
            try:
                text_ = render_prompt(row.content, row.variables, a.prompt_template_values or {})
            except PromptRenderError as exc:
                item.update(status="would_stop", message=exc.message)
                results.append(item)
                continue
            try:
                run = await start_eval(db, suites[a.id], current_user, draft={
                    "system_prompt": text_, "prompt": {"template_id": template_id, "version": version}})
                item.update(status="started", eval_run_id=run.id)
            except HTTPException as exc:
                await db.rollback()
                detail = exc.detail if isinstance(exc.detail, dict) else {}
                item.update(status="error", message=detail.get("message") or "Couldn't start its tests")
        results.append(item)
    logger.info("prompt_version_test user=%s template=%s version=%s started=%d", current_user.id, template_id,
                version, sum(1 for r in results if r["status"] == "started"))
    return {"status": "success", "data": results}


@router.get("/{template_id}/versions/{version}/tests", summary="The latest test of this version, per agent",
            response_model=PromptTestListResponse)
async def version_tests(
    template_id: str,
    version: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Each agent you may use that ran its tests with this version: the latest
    such eval, and the eval of the agent as it is that it was compared with."""
    from app.core.agent_access import Access, accessible_agents
    from app.models.eval import EvalRun
    await _get_template_or_404(template_id, current_user, db)
    agents = dict((await db.execute(select(Agent.id, Agent.name).where(
        Agent.prompt_template_id == template_id, accessible_agents(current_user.id, Access.USE)))).all())
    if not agents:
        return {"status": "success", "data": []}
    runs = (await db.execute(
        select(EvalRun).where(EvalRun.agent_id.in_(list(agents)), EvalRun.draft.is_not(None))
        .order_by(EvalRun.created_at.desc()).limit(500))).scalars().all()
    latest: dict[str, EvalRun] = {}
    for r in runs:
        tag = (r.draft or {}).get("prompt") or {}
        if tag.get("template_id") == template_id and tag.get("version") == version and r.agent_id not in latest:
            latest[r.agent_id] = r
    base_ids = [r.baseline_run_id for r in latest.values() if r.baseline_run_id]
    bases = {b.id: b for b in (await db.execute(select(EvalRun).where(EvalRun.id.in_(base_ids)))).scalars()} \
        if base_ids else {}

    def score(r: EvalRun | None) -> dict | None:
        if r is None:
            return None
        return {"status": r.status, "passed": r.passed, "failed": r.failed, "total": r.total_cases,
                "completed": r.completed_cases}
    return {"status": "success", "data": [
        {"agent_id": aid, "name": agents[aid], "eval_run_id": r.id, "suite_id": r.suite_id,
         "result": score(r), "live": score(bases.get(r.baseline_run_id))}
        for aid, r in sorted(latest.items(), key=lambda x: agents[x[0]].lower())]}


async def _refuse_if_agents_stop(
    db: AsyncSession, template_id: str, content: str, variables: list[dict],
) -> None:
    """409 when agents that follow the live version couldn't run this text
    with their values (a new required variable, a variable gone) — their runs
    would stop. Released anyway with ``force``."""
    from app.services import prompt_links
    rows = (await db.execute(
        select(Agent.prompt_template_values).where(
            prompt_links.linked(template_id), Agent.prompt_version_pinned.is_(None))
        .limit(prompt_links.MAX_DETACH))).scalars().all()
    stopped, why = 0, None
    for values in rows:
        try:
            render_prompt(content, variables, values or {})
        except PromptRenderError as exc:
            stopped += 1
            why = why or exc
    if stopped:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "RELEASE_WOULD_STOP_AGENTS", "agents": stopped, "variable": why.variable,
            "message": f"{stopped} agent{'s' if stopped > 1 else ''} that follow{'' if stopped > 1 else 's'} the live "
                       f"version would stop: {why.message}. Give the variable a default, or release anyway"})


async def _after_release(
    db: AsyncSession, request: Request, user: User, template: PromptTemplate, previous: int, version: int,
) -> int:
    """Audit a new live version, and tell who manages each agent that follows
    the live version (not pinned) — except *user*. Returns how many were told."""
    await record_audit(db, user.id, "prompt.released", request=request,
                       details=f"template_id={template.id} from=v{previous} to=v{version}")
    await record_activity(
        db, org_id=template.org_id, actor_id=user.id, event_type="prompt.released", target_type="prompt",
        target_id=template.id, target_name=template.name, summary=f"made version {version} of prompt {template.name} live",
        metadata={"version": version, "from_version": previous})
    from html import escape

    from app.core.agent_access import managers_of_many
    from app.models.notification import Notification
    from app.services import prompt_links
    following = (await db.execute(
        select(Agent).where(prompt_links.linked(template.id), Agent.prompt_version_pinned.is_(None))
        .limit(RELEASE_NOTIFY_AGENTS))).scalars().all()
    managers = await managers_of_many(db, list(following))
    told: set[str] = set()
    for agent in following:
        for user_id in managers.get(agent.id, []):
            if user_id == user.id:
                continue
            told.add(user_id)
            db.add(Notification(
                user_id=user_id, agent_id=agent.id, event="prompt_released",
                title=f"Prompt “{escape(template.name[:80])}” is now v{version}"[:200],
                body=(f"{escape(agent.name[:80])} follows its live version and uses v{version} "
                      f"from its next run (it was v{previous}).")[:500]))
    return len(told)


# ── Render (preview) ─────────────────────────────────────────


@router.post(
    "/{template_id}/render",
    summary="Render a template with variable values (preview)",
    response_model=PromptRenderResponse,
)
async def render_template(
    template_id: str,
    body: PromptRenderRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(prompt_render_rate_limit),
) -> dict:
    template = await _get_template_or_404(template_id, current_user, db)
    version_row = await _get_version(template_id, body.version or template.current_version, db)

    try:
        rendered = render_prompt(version_row.content, version_row.variables, body.values)
    except PromptRenderError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": exc.code, "message": exc.message},
        ) from exc

    return {
        "status": "success",
        "data": {
            "rendered": rendered,
            "version": version_row.version,
            "estimated_tokens": estimate_tokens(rendered),
        },
    }
