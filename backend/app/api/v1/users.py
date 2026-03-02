from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import change_password_rate_limit
from app.core.redis_client import revoke_refresh_token
from app.models.user import User
from app.schemas.responses import MessageResponse, UserResponse
from app.schemas.user import ChangePasswordRequest, UserOut, UserUpdate
from app.utils.security import hash_password, verify_password

router = APIRouter()


@router.get("/me", summary="Get current user profile", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)) -> dict:
    return {
        "status": "success",
        "data": UserOut.model_validate(current_user).model_dump(),
    }


@router.patch("/me", summary="Update current user profile", response_model=UserResponse)
async def update_profile(
    body: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if body.name is not None:
        current_user.name = body.name

    await db.commit()
    await db.refresh(current_user)

    return {
        "status": "success",
        "data": UserOut.model_validate(current_user).model_dump(),
    }


@router.post("/me/change-password", summary="Change account password", response_model=MessageResponse)
async def change_password(
    body: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(change_password_rate_limit),
) -> dict:
    if not verify_password(body.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_PASSWORD", "message": "Current password is incorrect"},
        )

    current_user.password_hash = hash_password(body.new_password)
    await db.commit()

    # Invalidate existing sessions
    await revoke_refresh_token(str(current_user.id))

    return {"status": "success", "message": "Password updated"}
