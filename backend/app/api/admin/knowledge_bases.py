"""Admin knowledge base moderation endpoints."""

import math
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.knowledge_base import KnowledgeBase
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.schemas.admin import (
    AdminKnowledgeBaseDetail,
    AdminKnowledgeBaseOut,
    AdminKnowledgeBaseUpdate,
    KnowledgeBaseSortField,
    SortOrder,
)
from app.services import admin_service

router = APIRouter()

# Mapping of sort field enum to SQLAlchemy columns
SORT_FIELD_MAP = {
    KnowledgeBaseSortField.NAME: KnowledgeBase.name,
    KnowledgeBaseSortField.DOCUMENT_COUNT: KnowledgeBase.total_documents,
    KnowledgeBaseSortField.CREATED_AT: KnowledgeBase.created_at,
}


@router.get("")
async def list_knowledge_bases(
    # ── Search ────────────────────────────────────────────
    search: str | None = Query(None, max_length=200, description="Search by name or description"),
    # ── Filters ───────────────────────────────────────────
    is_active: bool | None = Query(None, description="Filter by active status"),
    owner_email: str | None = Query(None, max_length=200, description="Search by owner email"),
    created_from: datetime | None = Query(None, description="Created after this date"),
    created_to: datetime | None = Query(None, description="Created before this date"),
    # ── Sorting ───────────────────────────────────────────
    sort_by: KnowledgeBaseSortField = Query(KnowledgeBaseSortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    # ── Pagination ────────────────────────────────────────
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    # ── Auth ──────────────────────────────────────────────
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all knowledge bases with advanced filtering, sorting, and pagination."""

    query = select(KnowledgeBase, User.email.label("owner_email")).join(
        User, KnowledgeBase.user_id == User.id
    )

    # ── Apply filters ─────────────────────────────────────
    filters = []

    if search:
        pattern = f"%{escape_like(search)}%"
        filters.append(
            or_(KnowledgeBase.name.ilike(pattern), KnowledgeBase.description.ilike(pattern))
        )

    if is_active is not None:
        filters.append(KnowledgeBase.is_active == is_active)

    if owner_email:
        filters.append(User.email.ilike(f"%{escape_like(owner_email)}%"))

    if created_from is not None:
        filters.append(KnowledgeBase.created_at >= created_from)

    if created_to is not None:
        filters.append(KnowledgeBase.created_at <= created_to)

    if filters:
        query = query.where(*filters)

    # ── Total count (with filters applied) ────────────────
    count_query = select(func.count()).select_from(
        select(KnowledgeBase.id).join(User, KnowledgeBase.user_id == User.id).subquery()
    )
    if filters:
        count_query = select(func.count()).select_from(
            select(KnowledgeBase.id).join(User, KnowledgeBase.user_id == User.id).where(*filters).subquery()
        )
    total = await db.scalar(count_query) or 0

    # ── Sorting ───────────────────────────────────────────
    sort_column = SORT_FIELD_MAP[sort_by]

    if sort_order == SortOrder.ASC:
        order_clause = sort_column.asc().nullslast()
    else:
        order_clause = sort_column.desc().nullslast()

    query = query.order_by(order_clause, KnowledgeBase.id.desc())

    # ── Offset pagination ─────────────────────────────────
    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit)

    result = await db.execute(query)
    rows = result.all()

    kbs_out = [
        AdminKnowledgeBaseOut(
            id=row.KnowledgeBase.id,
            name=row.KnowledgeBase.name,
            description=row.KnowledgeBase.description,
            is_active=row.KnowledgeBase.is_active,
            status=row.KnowledgeBase.status,
            total_documents=row.KnowledgeBase.total_documents,
            total_size_bytes=row.KnowledgeBase.total_size_bytes,
            owner_email=row.owner_email,
            user_id=row.KnowledgeBase.user_id,
            created_at=row.KnowledgeBase.created_at,
        )
        for row in rows
    ]

    total_pages = math.ceil(total / limit) if total > 0 else 1

    return {
        "status": "success",
        "data": kbs_out,
        "meta": {
            "page": page,
            "limit": limit,
            "total": total,
            "total_pages": total_pages,
        },
    }


@router.get("/{kb_id}")
async def get_knowledge_base(
    kb_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get full knowledge base details."""
    result = await db.execute(
        select(KnowledgeBase, User.email.label("owner_email"))
        .join(User, KnowledgeBase.user_id == User.id)
        .where(KnowledgeBase.id == kb_id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "KNOWLEDGE_BASE_NOT_FOUND", "message": "Knowledge base not found"},
        )

    kb = row.KnowledgeBase
    return {
        "status": "success",
        "data": AdminKnowledgeBaseDetail(
            id=kb.id,
            name=kb.name,
            description=kb.description,
            is_active=kb.is_active,
            status=kb.status,
            total_documents=kb.total_documents,
            total_size_bytes=kb.total_size_bytes,
            org_id=kb.org_id,
            owner_email=row.owner_email,
            user_id=kb.user_id,
            created_at=kb.created_at,
            updated_at=kb.updated_at,
        ),
    }


@router.patch("/{kb_id}")
async def update_knowledge_base(
    kb_id: str,
    data: AdminKnowledgeBaseUpdate,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Moderate a knowledge base (deactivate)."""
    result = await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id))
    kb = result.scalar_one_or_none()
    if not kb:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "KNOWLEDGE_BASE_NOT_FOUND", "message": "Knowledge base not found"},
        )

    updates = data.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CHANGES", "message": "No fields to update"},
        )

    # Record changes for audit
    changes = {}
    for key, value in updates.items():
        old_value = getattr(kb, key)
        if old_value != value:
            changes[key] = {"from": old_value, "to": value}
            setattr(kb, key, value)

    if not changes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CHANGES", "message": "No fields to update"},
        )

    await db.flush()

    await admin_service.record_admin_action(
        db, admin.id, "moderate_knowledge_base", "knowledge_base", kb_id,
        request=request, changes=changes,
    )

    return {"status": "success", "message": "Knowledge base updated"}
