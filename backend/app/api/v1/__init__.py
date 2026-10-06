from fastapi import APIRouter

from app.api.v1 import (
    audit_logs, auth, agents, runs, users, billing, api_keys, analytics,
    memories, examples, schedules, notification_settings, notifications, push,
    agent_templates, agent_versions, webhooks, workflows, marketplace, reviews,
    orgs, tools, files, ai_models, custom_tools, knowledge_bases, usage_alerts, org_activities, platform_keys,
    two_factor, mcp_servers, alert_rules, ab_testing, developer_docs,
    secrets, trace_exports, widgets, batch_runs, approvals, chat,
    prompt_templates, prompt_marketplace, eval_harness, optimizations, interop,
    artifacts,
)

router = APIRouter()

router.include_router(auth.router, prefix="/auth", tags=["auth"])
router.include_router(two_factor.router, prefix="/auth", tags=["auth"])
router.include_router(ai_models.router, prefix="/ai-models", tags=["ai-models"])
router.include_router(users.router, prefix="/users", tags=["users"])
router.include_router(tools.router, prefix="/tools", tags=["tools"])
router.include_router(agents.router, prefix="/agents", tags=["agents"])
router.include_router(runs.agents_router, prefix="/agents", tags=["runs"])
router.include_router(runs.runs_router, prefix="/runs", tags=["runs"])
router.include_router(chat.agents_chat_router, prefix="/agents", tags=["chat"])
router.include_router(chat.chat_router, prefix="/chat", tags=["chat"])
router.include_router(billing.router, prefix="/billing", tags=["billing"])
router.include_router(api_keys.router, prefix="/api-keys", tags=["api-keys"])
router.include_router(analytics.router, prefix="/analytics", tags=["analytics"])
router.include_router(agent_versions.router, prefix="/agents", tags=["agent-versions"])
router.include_router(memories.router, prefix="/agents", tags=["memories"])
router.include_router(examples.router, prefix="/agents", tags=["examples"])
router.include_router(schedules.router, prefix="/agents", tags=["schedules"])
router.include_router(notification_settings.router, prefix="/agents", tags=["notification-settings"])
router.include_router(notifications.router, prefix="/notifications", tags=["notifications"])
router.include_router(push.router, prefix="/push", tags=["push"])
router.include_router(agent_templates.router, prefix="/templates", tags=["templates"])
router.include_router(webhooks.management_router, prefix="/agents", tags=["webhooks"])
router.include_router(webhooks.trigger_router, prefix="/webhooks", tags=["webhooks"])
router.include_router(workflows.workflows_router, prefix="/workflows", tags=["workflows"])
router.include_router(workflows.workflow_runs_router, prefix="/workflow-runs", tags=["workflow-runs"])
# Register specific marketplace subpaths BEFORE the generic /marketplace/{id}
# router so they win the route match.
router.include_router(prompt_marketplace.router, prefix="/marketplace/prompts", tags=["prompts"])
router.include_router(marketplace.router, prefix="/marketplace", tags=["marketplace"])
router.include_router(reviews.router, prefix="/marketplace", tags=["reviews"])
router.include_router(orgs.router, prefix="/orgs", tags=["orgs"])
router.include_router(audit_logs.router, prefix="/audit-logs", tags=["audit-logs"])
router.include_router(custom_tools.router, prefix="/custom-tools", tags=["custom-tools"])
router.include_router(knowledge_bases.router, prefix="/knowledge-bases", tags=["knowledge-bases"])
router.include_router(knowledge_bases.agent_kb_router, prefix="/agents", tags=["knowledge-bases"])
router.include_router(usage_alerts.router, prefix="/usage-alerts", tags=["usage-alerts"])
router.include_router(org_activities.router, prefix="/org-activities", tags=["org-activities"])
router.include_router(platform_keys.router, prefix="/platform-keys", tags=["platform-keys"])
router.include_router(mcp_servers.router, prefix="/mcp-servers", tags=["mcp-servers"])
router.include_router(alert_rules.router, prefix="/alerts", tags=["alerts"])
router.include_router(ab_testing.router, prefix="/agents", tags=["ab-testing"])
router.include_router(eval_harness.router, prefix="/agents", tags=["eval-harness"])
router.include_router(optimizations.router, prefix="/agents", tags=["auto-optimize"])
router.include_router(interop.router, tags=["interop"])
router.include_router(interop.config_router, prefix="/agents", tags=["interop"])
router.include_router(files.router, prefix="/files", tags=["files"])
router.include_router(developer_docs.router, prefix="/developer", tags=["developer"])
router.include_router(secrets.router, prefix="/secrets", tags=["secrets"])
router.include_router(trace_exports.router, prefix="/trace-exports", tags=["observability"])
router.include_router(widgets.management_router, prefix="/agents", tags=["widgets"])
router.include_router(widgets.public_router, prefix="/widget", tags=["widgets"])
router.include_router(batch_runs.agents_router, prefix="/agents", tags=["batch-runs"])
router.include_router(batch_runs.batch_router, prefix="/batch-runs", tags=["batch-runs"])
router.include_router(approvals.router, prefix="/approvals", tags=["approvals"])
router.include_router(prompt_templates.router, prefix="/prompt-templates", tags=["prompts"])
router.include_router(artifacts.router, prefix="/artifacts", tags=["artifacts"])
