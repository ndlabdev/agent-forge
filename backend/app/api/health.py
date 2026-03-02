from fastapi import APIRouter
from datetime import datetime, timezone

from app.schemas.responses import HealthResponse

router = APIRouter()


@router.get("/health", summary="Service health check", response_model=HealthResponse)
async def health_check():
    return {
        "status": "healthy",
        "service": "agentforge-api",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
