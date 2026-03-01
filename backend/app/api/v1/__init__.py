from fastapi import APIRouter

from app.api.v1 import auth, agents, runs, users, billing

router = APIRouter()

router.include_router(auth.router, prefix="/auth", tags=["auth"])
router.include_router(users.router, prefix="/users", tags=["users"])
router.include_router(agents.router, prefix="/agents", tags=["agents"])
router.include_router(runs.agents_router, prefix="/agents", tags=["runs"])
router.include_router(runs.runs_router, prefix="/runs", tags=["runs"])
router.include_router(billing.router, prefix="/billing", tags=["billing"])
