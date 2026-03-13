"""Public AI model listing endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.ai_model import AIModel
from app.models.user import User
from app.schemas.ai_model import AIModelOut

router = APIRouter()


@router.get("")
async def list_active_models(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return all active AI models for agent creation/edit UI."""
    result = await db.execute(
        select(AIModel)
        .where(AIModel.is_active.is_(True))
        .order_by(AIModel.provider, AIModel.sort_order)
    )
    models = result.scalars().all()

    return {
        "status": "success",
        "data": [AIModelOut.model_validate(m) for m in models],
    }
