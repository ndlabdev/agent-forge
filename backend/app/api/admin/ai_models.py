"""Admin AI model management endpoints."""

import math

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.core.rate_limit import model_lifecycle_trigger_rate_limit
from app.models.ai_model import AIModel
from app.models.user import User
from app.schemas.admin import (
    AdminAIModelCreate,
    AdminAIModelOut,
    AdminAIModelUpdate,
    AIModelSortField,
    SortOrder,
)
from app.services import admin_service

router = APIRouter()


async def _get_model_or_404(model_id: str, db: AsyncSession) -> AIModel:
    result = await db.execute(select(AIModel).where(AIModel.id == model_id))
    model = result.scalar_one_or_none()
    if not model:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AI_MODEL_NOT_FOUND", "message": "AI model not found"},
        )
    return model


SORT_FIELD_MAP = {
    AIModelSortField.MODEL_ID: AIModel.model_id,
    AIModelSortField.PROVIDER: AIModel.provider,
    AIModelSortField.CREDIT_COST: AIModel.credit_cost,
    AIModelSortField.IS_ACTIVE: AIModel.is_active,
    AIModelSortField.SORT_ORDER: AIModel.sort_order,
    AIModelSortField.CREATED_AT: AIModel.created_at,
}


@router.get("")
async def list_ai_models(
    search: str | None = Query(None, max_length=200),
    provider: str | None = Query(None, max_length=30),
    is_active: bool | None = Query(None),
    # The weekly catalog poll adds every new provider model unpriced and off:
    # the list leaves them out unless asked for.
    needs_pricing: bool | None = Query(None),
    sort_by: AIModelSortField = Query(AIModelSortField.SORT_ORDER),
    sort_order: SortOrder = Query(SortOrder.ASC),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    query = select(AIModel)
    filters = []

    if search:
        from app.utils.query_helpers import escape_like
        pattern = f"%{escape_like(search)}%"
        filters.append(AIModel.model_id.ilike(pattern) | AIModel.display_name.ilike(pattern))

    if provider:
        filters.append(AIModel.provider == provider)

    if is_active is not None:
        filters.append(AIModel.is_active == is_active)

    if needs_pricing is not None:
        filters.append(AIModel.needs_pricing == needs_pricing)

    if filters:
        query = query.where(*filters)

    count_query = select(func.count()).select_from(AIModel)
    if filters:
        count_query = select(func.count()).select_from(
            select(AIModel.id).where(*filters).subquery()
        )
    total = await db.scalar(count_query) or 0

    sort_column = SORT_FIELD_MAP[sort_by]
    order_clause = sort_column.asc() if sort_order == SortOrder.ASC else sort_column.desc()
    query = query.order_by(order_clause, AIModel.id)

    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit)

    result = await db.execute(query)
    models = result.scalars().all()

    return {
        "status": "success",
        "data": [AdminAIModelOut.model_validate(m) for m in models],
        "meta": {
            "page": page,
            "limit": limit,
            "total": total,
            "total_pages": math.ceil(total / limit) if total > 0 else 1,
        },
    }


@router.get("/{model_id}")
async def get_ai_model(
    model_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    model = await _get_model_or_404(model_id, db)
    return {"status": "success", "data": AdminAIModelOut.model_validate(model)}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_ai_model(
    data: AdminAIModelCreate,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    # Check duplicate model_id
    existing = await db.scalar(
        select(AIModel.id).where(AIModel.model_id == data.model_id)
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "MODEL_EXISTS", "message": f"Model '{data.model_id}' already exists"},
        )

    model = AIModel(**data.model_dump())
    db.add(model)
    await db.flush()

    await admin_service.record_admin_action(
        db, admin.id, "create_ai_model", "ai_model", model.id,
        request=request, changes={"model_id": data.model_id},
    )

    from app.core.llm_router import invalidate_model_cache
    await invalidate_model_cache()

    return {"status": "success", "data": AdminAIModelOut.model_validate(model)}


@router.patch("/{model_id}")
async def update_ai_model(
    model_id: str,
    data: AdminAIModelUpdate,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    model = await _get_model_or_404(model_id, db)

    updates = data.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CHANGES", "message": "No fields to update"},
        )

    changes = {}
    for key, value in updates.items():
        old_value = getattr(model, key)
        if old_value != value:
            changes[key] = {"from": old_value, "to": value}
            setattr(model, key, value)

    if not changes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CHANGES", "message": "No effective changes"},
        )

    await db.flush()

    await admin_service.record_admin_action(
        db, admin.id, "update_ai_model", "ai_model", model_id,
        request=request, changes=changes,
    )

    from app.core.llm_router import invalidate_model_cache
    await invalidate_model_cache()

    return {"status": "success", "message": "AI model updated"}


@router.post("/{model_id}/toggle")
async def toggle_ai_model(
    model_id: str,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    model = await _get_model_or_404(model_id, db)

    old_status = model.is_active
    model.is_active = not old_status
    await db.flush()

    await admin_service.record_admin_action(
        db, admin.id, "toggle_ai_model", "ai_model", model_id,
        request=request,
        changes={"is_active": {"from": old_status, "to": model.is_active}},
    )

    from app.core.llm_router import invalidate_model_cache
    await invalidate_model_cache()

    return {
        "status": "success",
        "message": f"AI model {'activated' if model.is_active else 'deactivated'}",
        "data": {"is_active": model.is_active},
    }


@router.delete("/{model_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ai_model(
    model_id: str,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    model = await _get_model_or_404(model_id, db)

    # model_preference is a bare string (not a FK), so hard-deleting the model
    # would leave agents/templates pointing at a now-missing id. Repoint live
    # configs to "auto" (smart router) in the same transaction so nothing dangles
    # and the UI shows a real model. (Runtime select_model also fail-closes, and
    # historical agent_versions are covered by that fallback on restore.)
    from sqlalchemy import update as _sa_update
    from app.models.agent import Agent
    from app.models.agent_template import AgentTemplate
    for _tbl in (Agent, AgentTemplate):
        await db.execute(
            _sa_update(_tbl)
            .where(_tbl.model_preference == model.model_id)
            .values(model_preference="auto")
        )

    await admin_service.record_admin_action(
        db, admin.id, "delete_ai_model", "ai_model", model_id,
        request=request, changes={"model_id": model.model_id},
    )

    await db.delete(model)
    await db.flush()

    from app.core.llm_router import invalidate_model_cache
    await invalidate_model_cache()


# ── Model lifecycle (health check / catalog poll) ────────────


@router.post("/lifecycle/health-check", dependencies=[Depends(model_lifecycle_trigger_rate_limit)])
async def trigger_health_check(
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Run the daily health check synchronously and return its result.

    Rate-limited to 3 calls / 5 min per admin — each run does 3 outbound
    provider API calls plus DB writes; spamming would burn quota.
    """
    from app.workers.model_lifecycle import _run_health_check
    await admin_service.record_admin_action(
        db, admin.id, "trigger_model_health_check", "ai_model", "all",
        request=request,
    )
    await db.commit()
    result = await _run_health_check()
    return {"status": "success", "data": result}


@router.post("/lifecycle/catalog-poll", dependencies=[Depends(model_lifecycle_trigger_rate_limit)])
async def trigger_catalog_poll(
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Run the weekly catalog poll synchronously and return its result.

    Rate-limited to 3 calls / 5 min per admin.
    """
    from app.workers.model_lifecycle import _run_catalog_poll
    await admin_service.record_admin_action(
        db, admin.id, "trigger_model_catalog_poll", "ai_model", "all",
        request=request,
    )
    await db.commit()
    result = await _run_catalog_poll()
    return {"status": "success", "data": result}


@router.get("/lifecycle/events")
async def list_lifecycle_events(
    limit: int = Query(50, ge=1, le=200),
    event_type: str | None = Query(None, max_length=50),
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Return recent model lifecycle events for admin review."""
    from app.models.model_lifecycle_event import ModelLifecycleEvent

    query = select(ModelLifecycleEvent).order_by(ModelLifecycleEvent.created_at.desc()).limit(limit)
    if event_type:
        query = query.where(ModelLifecycleEvent.event_type == event_type)
    rows = (await db.execute(query)).scalars().all()
    return {
        "status": "success",
        "data": [
            {
                "id": r.id,
                "event_type": r.event_type,
                "provider": r.provider,
                "model_id": r.model_id,
                "severity": r.severity,
                "details": r.details,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }
