from fastapi import APIRouter

from app.api.admin import analytics, users, agents, runs, orgs, billing, audit_logs, tools, ai_models

router = APIRouter()

router.include_router(analytics.router, prefix="/analytics", tags=["admin-analytics"])
router.include_router(users.router, prefix="/users", tags=["admin-users"])
router.include_router(agents.router, prefix="/agents", tags=["admin-agents"])
router.include_router(runs.router, prefix="/runs", tags=["admin-runs"])
router.include_router(orgs.router, prefix="/orgs", tags=["admin-orgs"])
router.include_router(billing.router, prefix="/billing", tags=["admin-billing"])
router.include_router(audit_logs.router, prefix="/audit-logs", tags=["admin-audit-logs"])
router.include_router(tools.router, prefix="/tools", tags=["admin-tools"])
router.include_router(ai_models.router, prefix="/ai-models", tags=["admin-ai-models"])
