"""Public tool listing endpoint for agent creation UI."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_active_org, get_current_user
from app.core.database import get_db
from app.models.custom_tool import CustomTool
from app.models.tool import Tool
from app.models.user import User
from app.schemas.tool import ToolOut
from app.utils.query_helpers import custom_tool_visibility_filter

router = APIRouter()


@router.get("")
async def list_active_tools(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return all active tools (built-in + user's custom) for the agent creation/edit UI."""
    # Built-in tools
    result = await db.execute(
        select(
            Tool.name,
            Tool.display_name,
            Tool.description,
            Tool.input_schema,
            Tool.category,
        )
        .where(Tool.is_active.is_(True))
        .order_by(Tool.category, Tool.sort_order)
    )
    rows = result.all()
    data = [ToolOut.model_validate(row) for row in rows]

    # Custom tools (personal + org) — select only needed columns
    org_data = await get_active_org(current_user, db)
    org_id = org_data[1].id if org_data else None
    ct_filter = custom_tool_visibility_filter(CustomTool, user_id=current_user.id, org_id=org_id)

    custom_result = await db.execute(
        select(
            CustomTool.name,
            CustomTool.display_name,
            CustomTool.description,
            CustomTool.input_schema,
        )
        .where(ct_filter)
        .order_by(CustomTool.name)
        .limit(100)
    )

    for row in custom_result.all():
        data.append(ToolOut(
            name=row.name,
            display_name=row.display_name,
            description=row.description,
            input_schema=row.input_schema,
            category="custom",
            is_custom=True,
        ))

    return {
        "status": "success",
        "data": [t.model_dump() for t in data],
    }
