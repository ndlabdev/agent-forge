"""Admin platform API key management endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.platform_api_key import PlatformApiKey
from app.models.user import User
from app.utils.query_helpers import escape_like
from app.utils.admin_pagination import paginated_list, paginated_response
from app.schemas.admin import (
    AdminPlatformKeyDetail,
    AdminPlatformKeyOut,
    PlatformKeySortField,
    SortOrder,
)
from app.services import admin_service

router = APIRouter()

SORT_FIELD_MAP = {
    PlatformKeySortField.NAME: PlatformApiKey.name,
    PlatformKeySortField.LAST_USED_AT: PlatformApiKey.last_used_at,
    PlatformKeySortField.CREATED_AT: PlatformApiKey.created_at,
}


@router.get("")
async def list_platform_keys(
    search: str | None = Query(None, max_length=200, description="Search by name or key prefix"),
    owner_email: str | None = Query(None, max_length=200, description="Search by owner email"),
    is_active: bool | None = Query(None, description="Filter by active status"),
    sort_by: PlatformKeySortField = Query(PlatformKeySortField.CREATED_AT, description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort direction"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List all platform API keys with filtering, sorting, and pagination."""
    data_query = (
        select(PlatformApiKey, User.email.label("owner_email"))
        .join(User, PlatformApiKey.user_id == User.id)
    )
    count_base = (
        select(PlatformApiKey.id)
        .join(User, PlatformApiKey.user_id == User.id)
    )

    filters: list = []
    if search:
        pattern = f"%{escape_like(search)}%"
        filters.append(
            or_(PlatformApiKey.name.ilike(pattern), PlatformApiKey.key_prefix.ilike(pattern))
        )
    if owner_email:
        filters.append(User.email.ilike(f"%{escape_like(owner_email)}%"))
    if is_active is not None:
        filters.append(PlatformApiKey.is_active == is_active)

    rows, total = await paginated_list(
        db,
        data_query=data_query,
        count_base=count_base,
        filters=filters,
        sort_column=SORT_FIELD_MAP[sort_by],
        sort_order=sort_order,
        tiebreaker=PlatformApiKey.id,
        page=page,
        limit=limit,
    )

    items = [
        AdminPlatformKeyOut(
            id=row.PlatformApiKey.id,
            name=row.PlatformApiKey.name,
            key_prefix=row.PlatformApiKey.key_prefix,
            is_active=row.PlatformApiKey.is_active,
            request_count=row.PlatformApiKey.request_count,
            error_count=row.PlatformApiKey.error_count,
            last_used_at=row.PlatformApiKey.last_used_at,
            expires_at=row.PlatformApiKey.expires_at,
            owner_email=row.owner_email,
            user_id=row.PlatformApiKey.user_id,
            created_at=row.PlatformApiKey.created_at,
        )
        for row in rows
    ]

    return paginated_response(items, page=page, limit=limit, total=total)


@router.get("/{key_id}")
async def get_platform_key(
    key_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(PlatformApiKey, User.email.label("owner_email"))
        .join(User, PlatformApiKey.user_id == User.id)
        .where(PlatformApiKey.id == key_id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "KEY_NOT_FOUND", "message": "Platform API key not found"},
        )

    key = row.PlatformApiKey
    return {
        "status": "success",
        "data": AdminPlatformKeyDetail(
            id=key.id, name=key.name, key_prefix=key.key_prefix,
            is_active=key.is_active, request_count=key.request_count,
            error_count=key.error_count, last_used_at=key.last_used_at,
            expires_at=key.expires_at, owner_email=row.owner_email,
            user_id=key.user_id, created_at=key.created_at,
            scopes=key.scopes or [],
        ),
    }


@router.patch("/{key_id}/revoke")
async def revoke_platform_key(
    key_id: str,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Revoke (deactivate) a platform API key."""
    result = await db.execute(
        select(PlatformApiKey).where(PlatformApiKey.id == key_id)
    )
    key = result.scalar_one_or_none()
    if not key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "KEY_NOT_FOUND", "message": "Platform API key not found"},
        )

    if not key.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "ALREADY_REVOKED", "message": "Key is already revoked"},
        )

    changes = {"is_active": {"from": True, "to": False}}
    key.is_active = False
    await db.flush()

    await admin_service.record_admin_action(
        db, admin.id, "revoke_platform_key", "platform_api_key", key_id,
        request=request, changes=changes,
    )

    return {"status": "success", "message": "Platform API key revoked"}
