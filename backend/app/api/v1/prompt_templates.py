"""Prompt Library — reusable system-prompt templates with immutable versioning."""

from __future__ import annotations

import logging
import secrets as _secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_active_org, get_current_user
from app.core import org_scope
from app.models.org_member import OrgMember
from app.core.database import get_db
from app.core.rate_limit import (
    prompt_create_rate_limit,
    prompt_publish_rate_limit,
    prompt_render_rate_limit,
    prompt_version_rate_limit,
)
from app.models.prompt_template import PromptTemplate, PromptTemplateVersion
from app.models.user import User
from app.utils.audit import record_audit
from app.schemas.prompt_template import (
    PromptPublishRequest,
    PromptRenderRequest,
    PromptTemplateCreate,
    PromptTemplateUpdate,
    PromptVersionCreate,
)
from app.schemas.responses import (
    MessageResponse,
    PromptRenderResponse,
    PromptTemplateDetailResponse,
    PromptTemplateListResponse,
    PromptTemplateResponse,
    PromptVersionListResponse,
    PromptVersionResponse,
)
from app.services.prompt_render import (
    PromptRenderError,
    content_hash,
    contains_secret_reference,
    estimate_tokens,
    render_prompt,
)

logger = logging.getLogger(__name__)
router = APIRouter()

LIST_LIMIT = 100
SLUG_RANDOM_SUFFIX_BYTES = 4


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


def _slugify(name: str) -> str:
    """Conservative ASCII slug — lowercase, hyphenated, alnum-only."""
    import re
    cleaned = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    cleaned = cleaned[:100] or "prompt"
    return f"{cleaned}-{_secrets.token_hex(SLUG_RANDOM_SUFFIX_BYTES)}"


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
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    query = (
        select(PromptTemplate)
        .where(await visible_templates(db, current_user), PromptTemplate.is_active.is_(True))
        .order_by(PromptTemplate.updated_at.desc())
        .limit(LIST_LIMIT)
    )
    if category:
        query = query.where(PromptTemplate.category == category)
    if search:
        from app.utils.query_helpers import escape_like
        pattern = f"%{escape_like(search)}%"
        query = query.where(
            or_(PromptTemplate.name.ilike(pattern), PromptTemplate.description.ilike(pattern))
        )

    rows = (await db.execute(query)).scalars().all()
    managed = await _managed_orgs(db, current_user.id, {t.org_id for t in rows if t.org_id})
    return {
        "status": "success",
        "data": [
            {**{c.name: getattr(t, c.name) for c in PromptTemplate.__table__.columns},
             "can_manage": t.org_id in managed if t.org_id else t.user_id == current_user.id}
            for t in rows
        ],
    }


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
    version = PromptTemplateVersion(
        template_id=None,  # set after flush
        version=1,
        content=body.content,
        variables=[v.model_dump() for v in body.variables],
        estimated_tokens=estimate_tokens(body.content),
        content_hash=content_hash(body.content),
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

    # Invalidate header cache so engine picks up new metadata immediately
    from app.core.response_cache import cache_invalidate
    await cache_invalidate(f"prompt:current:{template.id}")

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
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    template = await _get_template_or_404(template_id, current_user, db, manage=True)
    was_public = template.is_public
    await record_audit(
        db, current_user.id, "prompt.deleted", request=request,
        details=f"template_id={template_id} name={template.name!r}",
    )
    await db.delete(template)
    await db.commit()
    # Engine resolver caches both current_version (5min) and immutable
    # content keys (24h). Without explicit invalidation, an agent run started
    # within the cache window would still resolve the deleted template's
    # content. Wildcard scan covers every cached version for this id.
    from app.core.response_cache import cache_invalidate
    await cache_invalidate(f"prompt:current:{template_id}")
    await cache_invalidate(f"prompt:content:{template_id}:*")
    if was_public:
        await cache_invalidate("prompt_marketplace:count:*")
    logger.info("prompt_deleted user=%s template=%s", current_user.id, template_id)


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
            .where(PromptTemplateVersion.template_id == template_id)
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


@router.post(
    "/{template_id}/versions",
    status_code=status.HTTP_201_CREATED,
    summary="Create a new version (bumps current_version)",
    response_model=PromptVersionResponse,
)
async def create_version(
    template_id: str,
    body: PromptVersionCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(prompt_version_rate_limit),
) -> dict:
    # Lock the template row to serialize concurrent version bumps.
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
    await _require_manage(db, current_user, locked)

    # Guardrail: a published prompt must not start referencing secrets
    if locked.is_public and contains_secret_reference(body.content):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "SECRET_REFERENCE_IN_PUBLIC",
                "message": "Public prompts cannot reference {{SECRET_*}} placeholders",
            },
        )

    next_version = locked.current_version + 1
    new_version = PromptTemplateVersion(
        template_id=template_id,
        version=next_version,
        content=body.content,
        variables=[v.model_dump() for v in body.variables],
        estimated_tokens=estimate_tokens(body.content),
        content_hash=content_hash(body.content),
        changelog=body.changelog,
        created_by=current_user.id,
    )
    db.add(new_version)
    locked.current_version = next_version

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        msg = str(exc.orig) if exc.orig else str(exc)
        if "uq_prompt_versions_template_hash" in msg:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "DUPLICATE_CONTENT",
                    "message": "Content identical to an existing version of this template",
                },
            ) from exc
        if "uq_prompt_versions_template_version" in msg:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "VERSION_RACE", "message": "Concurrent version bump, please retry"},
            ) from exc
        raise

    # Invalidate the "current version" cache; immutable content keys stay valid.
    from app.core.response_cache import cache_invalidate
    await cache_invalidate(f"prompt:current:{template_id}")

    await db.refresh(new_version)
    logger.info(
        "prompt_version_created user=%s template=%s version=%s",
        current_user.id, template_id, next_version,
    )
    return {
        "status": "success",
        "data": {c.name: getattr(new_version, c.name) for c in PromptTemplateVersion.__table__.columns},
    }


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
    await _get_template_or_404(template_id, current_user, db)
    version_row = await _get_version(template_id, body.version, db)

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


# ── Publish / Unpublish ──────────────────────────────────────


@router.post(
    "/{template_id}/publish",
    summary="Publish prompt to marketplace (allocates slug)",
    response_model=PromptTemplateResponse,
)
async def publish_template(
    template_id: str,
    body: PromptPublishRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(prompt_publish_rate_limit),
) -> dict:
    # Publishing puts its prompt before everyone: yours; an organization's, its
    # owner or an admin (as for its agents: docs/ORG_PLAN.md §7.4 B).
    template = await _get_template_or_404(template_id, current_user, db, manage=True)

    # Block publishing if the active version references secrets
    current = await _get_version(template_id, template.current_version, db)
    if contains_secret_reference(current.content):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "SECRET_REFERENCE_IN_PUBLIC",
                "message": "Cannot publish: current version references {{SECRET_*}}",
            },
        )

    desired_slug = body.slug or _slugify(template.name)
    template.slug = desired_slug
    template.is_public = True
    template.published_at = datetime.now(timezone.utc)

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        if "uq_prompts_slug" in str(exc.orig or exc):
            # Retry once with a random suffix; if user picked a slug, surface conflict.
            if body.slug:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={"code": "SLUG_TAKEN", "message": "Slug already in use"},
                ) from exc
            template.slug = _slugify(template.name)
            template.is_public = True
            template.published_at = datetime.now(timezone.utc)
            await db.commit()
        else:
            raise

    await db.refresh(template)
    await record_audit(
        db, current_user.id, "prompt.published", request=request,
        details=f"template_id={template_id} slug={template.slug}",
    )
    await db.commit()
    # Marketplace count cache (60s TTL) hides newly-published prompts from
    # the listing until expiry. Invalidate so authors see their prompt land
    # immediately after publish.
    from app.core.response_cache import cache_invalidate
    await cache_invalidate("prompt_marketplace:count:*")
    logger.info(
        "prompt_published user=%s template=%s slug=%s",
        current_user.id, template_id, template.slug,
    )
    return {
        "status": "success",
        "data": {c.name: getattr(template, c.name) for c in PromptTemplate.__table__.columns},
    }


@router.post(
    "/{template_id}/unpublish",
    summary="Unpublish prompt from marketplace",
    response_model=MessageResponse,
)
async def unpublish_template(
    template_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    template = await _get_template_or_404(template_id, current_user, db, manage=True)
    template.is_public = False
    await record_audit(
        db, current_user.id, "prompt.unpublished", request=request,
        details=f"template_id={template_id}",
    )
    await db.commit()
    from app.core.response_cache import cache_invalidate
    await cache_invalidate("prompt_marketplace:count:*")
    logger.info("prompt_unpublished user=%s template=%s", current_user.id, template_id)
    return {"status": "success", "message": "Unpublished"}
