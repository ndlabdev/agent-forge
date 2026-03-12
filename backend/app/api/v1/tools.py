"""Public tool listing endpoint for agent creation UI."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.tool import Tool
from app.models.user import User
from app.schemas.tool import ToolOut

router = APIRouter()


@router.get("")
async def list_active_tools(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return all active tools for the agent creation/edit UI."""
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

    return {
        "status": "success",
        "data": [ToolOut.model_validate(row) for row in rows],
    }
