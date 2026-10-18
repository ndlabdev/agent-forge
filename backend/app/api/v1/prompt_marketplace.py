"""Public marketplace for prompt-library templates."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, selected_org_id
from app.core.database import get_db, get_read_db
from app.core.rate_limit import prompt_clone_rate_limit
from app.models.prompt_template import PromptTemplate, PromptTemplateVersion
from app.models.user import User
from app.schemas.prompt_template import MarketplacePromptOut
from app.schemas.responses import (
    MarketplacePromptListResponse,
    MarketplacePromptResponse,
    PromptTemplateDetailResponse,
)
from app.services.prompt_render import content_hash, estimate_tokens
from app.utils.pagination import decode_cursor, encode_cursor
from app.utils.query_helpers import escape_like

logger = logging.getLogger(__name__)
router = APIRouter()

LIST_LIMIT_MAX = 100
LIST_LIMIT_DEFAULT = 20
NAME_MAX = 200
CLONE_SUFFIX = " (Clone)"


def _public_filter():
    return and_(PromptTemplate.is_public.is_(True), PromptTemplate.is_active.is_(True))


def _marketplace_row(template: PromptTemplate, creator_name: str, creator_id: str) -> dict:
    return MarketplacePromptOut(
        id=template.id,
        name=template.name,
        slug=template.slug,
        description=template.description,
        category=template.category,
        icon=template.icon,
        tags=template.tags,
        current_version=template.current_version,
        clone_count=template.clone_count,
        use_count=template.use_count,
        creator_name=creator_name,
        creator_id=creator_id,
        published_at=template.published_at,
        created_at=template.created_at,
        updated_at=template.updated_at,
    ).model_dump()


@router.get(
    "",
    summary="Browse public prompt templates",
    response_model=MarketplacePromptListResponse,
)
async def list_marketplace_prompts(
    cursor: str | None = Query(None),
    limit: int = Query(LIST_LIMIT_DEFAULT, ge=1, le=LIST_LIMIT_MAX),
    search: str | None = Query(None, max_length=200),
    category: str | None = Query(None, max_length=50),
    tag: str | None = Query(None, max_length=30),
    include_total: bool = Query(True),
    current_user: User = Depends(get_current_user),  # noqa: ARG001 — auth gate
    db: AsyncSession = Depends(get_read_db),
) -> dict:
    base = _public_filter()
    query = (
        select(
            PromptTemplate,
            func.coalesce(User.name, "Anonymous").label("creator_name"),
            User.id.label("creator_id"),
        )
        .join(User, PromptTemplate.user_id == User.id)
        .where(base)
        .order_by(PromptTemplate.created_at.desc(), PromptTemplate.id.desc())
        .limit(limit + 1)
    )

    extra_filters = []
    if search:
        pattern = f"%{escape_like(search)}%"
        extra_filters.append(
            or_(PromptTemplate.name.ilike(pattern), PromptTemplate.description.ilike(pattern))
        )
    if category:
        extra_filters.append(PromptTemplate.category == category)
    if tag:
        # JSONB array contains — uses GIN index gix_prompts_tags_public
        extra_filters.append(PromptTemplate.tags.contains([tag.lower()]))

    for f in extra_filters:
        query = query.where(f)

    if cursor:
        try:
            cursor_ts, cursor_id = decode_cursor(cursor)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_CURSOR", "message": "Cursor is not valid"},
            ) from exc
        query = query.where(
            or_(
                PromptTemplate.created_at < cursor_ts,
                and_(PromptTemplate.created_at == cursor_ts, PromptTemplate.id < cursor_id),
            )
        )

    total: int | None = None
    if include_total:
        from app.core.response_cache import cache_get, cache_set
        cache_key = f"prompt_marketplace:count:{search or ''}:{category or ''}:{tag or ''}"
        cached = await cache_get(cache_key)
        if cached is not None:
            total = int(cached)
        else:
            count_q = select(func.count()).select_from(PromptTemplate).where(base)
            for f in extra_filters:
                count_q = count_q.where(f)
            total = (await db.execute(count_q)).scalar() or 0
            await cache_set(cache_key, total, ttl_seconds=30)

    rows = (await db.execute(query)).all()
    has_more = len(rows) > limit
    items = rows[:limit]
    next_cursor = (
        encode_cursor(items[-1][0].created_at, items[-1][0].id)
        if has_more and items else None
    )

    data = [_marketplace_row(t, name, uid) for t, name, uid in items]
    return {
        "status": "success",
        "data": data,
        "meta": {"next_cursor": next_cursor, "total": total},
    }


@router.get(
    "/{slug}",
    summary="View public prompt detail",
    response_model=MarketplacePromptResponse,
)
async def get_marketplace_prompt(
    slug: str,
    current_user: User = Depends(get_current_user),  # noqa: ARG001
    db: AsyncSession = Depends(get_read_db),
) -> dict:
    row = (
        await db.execute(
            select(
                PromptTemplate,
                func.coalesce(User.name, "Anonymous").label("creator_name"),
                User.id.label("creator_id"),
            )
            .join(User, PromptTemplate.user_id == User.id)
            .where(and_(PromptTemplate.slug == slug, _public_filter()))
        )
    ).one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PROMPT_NOT_FOUND", "message": "Public prompt not found"},
        )
    template, creator_name, creator_id = row
    return {"status": "success", "data": _marketplace_row(template, creator_name, creator_id)}


@router.post(
    "/{template_id}/clone",
    status_code=status.HTTP_201_CREATED,
    summary="Clone a public prompt into your library",
    response_model=PromptTemplateDetailResponse,
)
async def clone_marketplace_prompt(
    template_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(prompt_clone_rate_limit),
) -> dict:
    source = (
        await db.execute(
            select(PromptTemplate).where(
                and_(PromptTemplate.id == template_id, _public_filter())
            )
        )
    ).scalar_one_or_none()
    if not source:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PROMPT_NOT_FOUND", "message": "Public prompt not found"},
        )

    source_version = (
        await db.execute(
            select(PromptTemplateVersion).where(
                PromptTemplateVersion.template_id == template_id,
                PromptTemplateVersion.version == source.current_version,
            )
        )
    ).scalar_one_or_none()
    if not source_version:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "PROMPT_VERSION_MISSING", "message": "Source version unavailable"},
        )

    # Generate a name unique to the clone's scope (personal or org).
    base_name = source.name[: NAME_MAX - len(CLONE_SUFFIX)] + CLONE_SUFFIX
    candidate = base_name
    suffix = 1
    while True:
        clash = (
            await db.execute(
                select(PromptTemplate.id).where(
                    PromptTemplate.name == candidate,
                    or_(
                        and_(
                            PromptTemplate.user_id == current_user.id,
                            PromptTemplate.org_id.is_(None),
                        ),
                        PromptTemplate.org_id == selected_org_id(current_user),
                    ) if selected_org_id(current_user) else and_(
                        PromptTemplate.user_id == current_user.id,
                        PromptTemplate.org_id.is_(None),
                    ),
                ).limit(1)
            )
        ).scalar_one_or_none()
        if not clash:
            break
        suffix += 1
        candidate = f"{base_name[: NAME_MAX - 4]} {suffix}"
        if suffix > 99:  # circuit breaker
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "NAME_CLASH", "message": "Could not generate unique name"},
            )

    clone = PromptTemplate(
        user_id=current_user.id,
        org_id=selected_org_id(current_user),
        name=candidate,
        description=source.description,
        category=source.category,
        icon=source.icon,
        tags=list(source.tags or []),
        current_version=1,
        is_public=False,
    )
    db.add(clone)
    await db.flush()

    db.add(PromptTemplateVersion(
        template_id=clone.id,
        version=1,
        content=source_version.content,
        variables=list(source_version.variables or []),
        estimated_tokens=estimate_tokens(source_version.content),
        content_hash=content_hash(source_version.content),
        changelog=f"Cloned from marketplace: {source.slug}",
        created_by=current_user.id,
    ))

    # Atomic clone_count increment on the source
    await db.execute(
        update(PromptTemplate)
        .where(PromptTemplate.id == template_id)
        .values(clone_count=PromptTemplate.clone_count + 1)
    )

    await db.commit()
    await db.refresh(clone)

    logger.info(
        "prompt_cloned user=%s source=%s clone=%s",
        current_user.id, template_id, clone.id,
    )

    new_version = (
        await db.execute(
            select(PromptTemplateVersion).where(
                PromptTemplateVersion.template_id == clone.id,
                PromptTemplateVersion.version == 1,
            )
        )
    ).scalar_one()

    return {
        "status": "success",
        "data": {
            **{c.name: getattr(clone, c.name) for c in PromptTemplate.__table__.columns},
            "current": {c.name: getattr(new_version, c.name) for c in PromptTemplateVersion.__table__.columns},
        },
    }
