"""Custom tool CRUD and test endpoints."""

import json
import logging
import time

from fastapi import APIRouter, Depends, HTTPException, Query, status

logger = logging.getLogger(__name__)
from sqlalchemy import and_, or_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_active_org, get_current_user
from app.core.database import get_db
from app.core.rate_limit import check_rate_limit, custom_tool_create_rate_limit
from app.models.custom_tool import CustomTool
from app.models.user import User
from app.schemas.custom_tool import (
    CUSTOM_TOOL_LIMITS,
    CustomToolCreate,
    CustomToolOut,
    CustomToolTestRequest,
    CustomToolTestResponse,
    CustomToolUpdate,
)
from app.tools.registry import ALL_TOOL_NAMES
from app.utils.crypto import decrypt_api_key, encrypt_api_key
from app.core import org_scope
from app.utils.query_helpers import escape_like

router = APIRouter()


def _tool_response(tool: CustomTool, can_manage: bool = True) -> dict:
    out = CustomToolOut.model_validate(tool).model_dump()
    # Whose it is, and whether you may change it (core/org_scope).
    out["scope"] = "org" if tool.org_id else "personal"
    out["can_manage"] = can_manage
    out["has_auth"] = tool.auth_type is not None and tool.auth_type != "none"
    # Never expose auth secrets (belt-and-suspenders: schema already excludes these)
    out.pop("auth_config", None)
    out.pop("auth_config_encrypted", None)
    return {"status": "success", "data": out}


def _visibility_filter(user: User, org_data: tuple | None):
    """Custom tools the person sees: their personal ones, and those of the
    organization they are in and have selected — not a viewer (core/org_scope.seen_org)."""
    org_id = org_scope.seen_org(org_data)
    return and_(CustomTool.is_active.is_(True), org_scope.visible(CustomTool, user.id, org_id))


@router.get("", summary="List custom tools")
async def list_custom_tools(
    search: str | None = Query(default=None, max_length=200),
    method: str | None = Query(default=None, max_length=10),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    org_data = await get_active_org(current_user, db)
    base_filter = _visibility_filter(current_user, org_data)

    query = (
        select(CustomTool)
        .where(base_filter)
        .order_by(CustomTool.created_at.desc())
        .limit(100)
    )

    if search:
        pattern = f"%{escape_like(search)}%"
        query = query.where(or_(
            CustomTool.name.ilike(pattern),
            CustomTool.display_name.ilike(pattern),
            CustomTool.description.ilike(pattern),
        ))
    if method:
        query = query.where(CustomTool.http_method == method.upper())

    result = await db.execute(query)
    tools = result.scalars().all()

    # The organization's tools are its owner's and admins' to change: one role lookup.
    manages_org = bool(org_data) and org_data[0].role in org_scope.MANAGERS
    data = [_tool_response(t, can_manage=(manages_org if t.org_id else t.user_id == current_user.id))["data"]
            for t in tools]

    return {"status": "success", "data": data}


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a custom tool")
async def create_custom_tool(
    body: CustomToolCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(custom_tool_create_rate_limit),
) -> dict:
    if current_user.tier == "free":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Custom tools require a Pro or Business plan.",
        )

    # Check name doesn't collide with built-in tools
    if body.name in ALL_TOOL_NAMES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "NAME_RESERVED", "message": f"'{body.name}' is a built-in tool name"},
        )

    # Check tier limit
    tier_limit = CUSTOM_TOOL_LIMITS.get(current_user.tier, 20)
    count_result = await db.execute(
        select(func.count()).select_from(CustomTool).where(
            and_(CustomTool.user_id == current_user.id, CustomTool.is_active.is_(True))
        )
    )
    current_count = count_result.scalar() or 0
    if current_count >= tier_limit:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "LIMIT_REACHED",
                "message": f"Custom tool limit reached ({tier_limit} for {current_user.tier} tier)",
            },
        )

    # Check unique name per user (include inactive to avoid DB constraint violation on soft-deleted tools)
    existing = await db.execute(
        select(CustomTool.id, CustomTool.is_active).where(
            and_(
                CustomTool.user_id == current_user.id,
                CustomTool.name == body.name,
            )
        )
    )
    existing_row = existing.first()
    if existing_row:
        if existing_row.is_active:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "NAME_EXISTS", "message": f"You already have a custom tool named '{body.name}'"},
            )
        # Reactivate soft-deleted tool by removing it first (avoids unique constraint)
        deleted_tool = (await db.execute(
            select(CustomTool).where(CustomTool.id == existing_row.id)
        )).scalar_one()
        await db.delete(deleted_tool)
        await db.flush()

    org_id = None
    if body.org_tool:
        org_data = await get_active_org(current_user, db)
        if not org_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "NOT_IN_ORG", "message": "You are not in an organization"},
            )
        _, org = org_data
        # The organization's tools are its owner's and admins' to add (core/org_scope).
        if not await org_scope.can_share_with_org(db, current_user.id, org.id):
            raise HTTPException(status.HTTP_403_FORBIDDEN, {
                "code": "ORG_ADMIN_REQUIRED",
                "message": "Only the organization's owner or an admin can add its tools"})
        org_id = org.id

    # Encrypt auth secrets before storage
    encrypted_auth = None
    if body.auth_config and body.auth_type and body.auth_type != "none":
        encrypted_auth = encrypt_api_key(json.dumps(body.auth_config))

    tool = CustomTool(
        user_id=current_user.id,
        org_id=org_id,
        name=body.name,
        display_name=body.display_name,
        description=body.description,
        input_schema=body.input_schema,
        http_method=body.http_method,
        url_template=body.url_template,
        headers_template=body.headers_template,
        body_template=body.body_template,
        query_params_template=body.query_params_template,
        auth_type=body.auth_type,
        auth_config_encrypted=encrypted_auth,
        timeout_seconds=body.timeout_seconds,
        test_payload=body.test_payload,
    )
    db.add(tool)
    await db.commit()
    await db.refresh(tool)
    return _tool_response(tool)


@router.get("/{tool_id}", summary="Get custom tool by ID")
async def get_custom_tool(
    tool_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tool = await _get_owned_custom_tool(tool_id, current_user, db)
    return _tool_response(tool, can_manage=await org_scope.can_manage(db, current_user.id, tool))


@router.put("/{tool_id}", summary="Update a custom tool")
async def update_custom_tool(
    tool_id: str,
    body: CustomToolUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tool = await _get_owned_custom_tool(tool_id, current_user, db)

    # Your personal tool, or the organization's as its owner or an admin — not
    # whoever made it (someone who has left can't repoint it: docs/ORG_PLAN.md F12).
    if not await org_scope.can_manage(db, current_user.id, tool):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ORG_ADMIN_REQUIRED", "message": "Only the organization's owner or an admin can change its tools"},
        )

    updates = body.model_dump(exclude_unset=True)

    # Encrypt auth_config if provided
    if "auth_config" in updates and updates["auth_config"]:
        auth_type = updates.get("auth_type", tool.auth_type)
        if auth_type and auth_type != "none":
            updates["auth_config_encrypted"] = encrypt_api_key(json.dumps(updates.pop("auth_config")))
        else:
            updates.pop("auth_config", None)
    else:
        updates.pop("auth_config", None)

    for field, value in updates.items():
        setattr(tool, field, value)

    await db.commit()
    await db.refresh(tool)
    return _tool_response(tool)


@router.delete("/{tool_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a custom tool (soft delete)")
async def delete_custom_tool(
    tool_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    tool = await _get_owned_custom_tool(tool_id, current_user, db)

    if not await org_scope.can_manage(db, current_user.id, tool):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ORG_ADMIN_REQUIRED", "message": "Only the organization's owner or an admin can delete its tools"},
        )

    tool.is_active = False
    await db.commit()


@router.post("/{tool_id}/test", summary="Test a custom tool with sample input")
async def test_custom_tool(
    tool_id: str,
    body: CustomToolTestRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Rate limit: 10 tool tests per minute per user (prevents HTTP proxy abuse)
    await check_rate_limit(f"rl:tool_test:{current_user.id}", limit=10, window_seconds=60)

    tool = await _get_owned_custom_tool(tool_id, current_user, db)

    from app.tools.custom_tool_executor import CustomToolExecutor

    executor = CustomToolExecutor.from_model(tool)
    t0 = time.monotonic()

    try:
        result = await executor.execute(**body.input_params)
        latency_ms = round((time.monotonic() - t0) * 1000)

        # Parse executor result for structured response
        lines = result.content.split("\n")
        status_code = 0
        headers_dict: dict[str, str] = {}
        body_text = result.content

        for line in lines:
            if line.startswith("Status: "):
                try:
                    status_code = int(line.split(" ")[1])
                except (ValueError, IndexError):
                    pass
            elif line.startswith("Headers: "):
                try:
                    headers_dict = json.loads(line[9:])
                except (json.JSONDecodeError, ValueError):
                    pass

        body_idx = result.content.find("\nBody:\n")
        if body_idx != -1:
            body_text = result.content[body_idx + 7:]

        return {
            "status": "success",
            "data": CustomToolTestResponse(
                status_code=status_code,
                headers=headers_dict,
                body=body_text,
                latency_ms=latency_ms,
                is_error=result.is_error,
                error_message=result.content if result.is_error else None,
            ).model_dump(),
        }
    except Exception as exc:
        from app.core.providers.errors import sanitize_error
        logger.exception("custom_tool_test_failed tool=%s user=%s", tool_id, current_user.id)
        latency_ms = round((time.monotonic() - t0) * 1000)
        return {
            "status": "success",
            "data": CustomToolTestResponse(
                status_code=0,
                headers={},
                body="",
                latency_ms=latency_ms,
                is_error=True,
                error_message=sanitize_error(exc, is_byok=False),
            ).model_dump(),
        }


async def _get_owned_custom_tool(tool_id: str, user: User, db: AsyncSession) -> CustomTool:
    """Fetch a custom tool the user has access to (personal or org)."""
    org_data = await get_active_org(user, db)
    base_filter = _visibility_filter(user, org_data)

    result = await db.execute(
        select(CustomTool).where(and_(CustomTool.id == tool_id, base_filter))
    )
    tool = result.scalar_one_or_none()
    if not tool:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "CUSTOM_TOOL_NOT_FOUND", "message": "Custom tool not found"},
        )
    return tool
