from fastapi import APIRouter

from app.api.admin import (
    analytics, users, agents, runs, orgs, billing, audit_logs, tools, ai_models,
    workflows, workflow_runs, knowledge_bases, marketplace, custom_tools,
    mcp_servers, schedules, webhooks, ab_tests, fine_tuning, alert_rules, platform_keys,
    chat,
)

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
router.include_router(workflows.router, prefix="/workflows", tags=["admin-workflows"])
router.include_router(workflow_runs.router, prefix="/workflow-runs", tags=["admin-workflow-runs"])
router.include_router(knowledge_bases.router, prefix="/knowledge-bases", tags=["admin-knowledge-bases"])
router.include_router(marketplace.router, prefix="/marketplace", tags=["admin-marketplace"])
router.include_router(custom_tools.router, prefix="/custom-tools", tags=["admin-custom-tools"])
router.include_router(mcp_servers.router, prefix="/mcp-servers", tags=["admin-mcp-servers"])
router.include_router(schedules.router, prefix="/schedules", tags=["admin-schedules"])
router.include_router(webhooks.router, prefix="/webhooks", tags=["admin-webhooks"])
router.include_router(ab_tests.router, prefix="/ab-tests", tags=["admin-ab-tests"])
router.include_router(fine_tuning.router, prefix="/fine-tuning", tags=["admin-fine-tuning"])
router.include_router(alert_rules.router, prefix="/alert-rules", tags=["admin-alert-rules"])
router.include_router(platform_keys.router, prefix="/platform-keys", tags=["admin-platform-keys"])
router.include_router(chat.router, prefix="/chat/sessions", tags=["admin-chat"])
