"""Activity: the last 90 days from the records (docs/ACTIVITY_PLAN.md Q5).

Before this, only an organization's agents, members and runs were recorded.
What other tables already say — who made which agent, knowledge base,
document, tool, server, secret, schedule, webhook, widget or API key, and
when; agents moved to the trash; tests run; Auto-Optimize revisions applied;
your own agents' saved versions; tool approvals and prompt releases kept in
the audit log — becomes Activity lines, each marked ``from_records``.

Only what says who did it: an organization's agent versions don't (nobody
recorded who saved them) and are left out, as are prompts deleted (nothing
says which space they were in). A line already recorded (the same kind of
change to the same thing) isn't added twice.

Also an index on created_at, for keeping a year of lines (Q6).

Revision ID: ac1h2i3s4t5y
Revises: ac0a1c2t3v4y
Create Date: 2026-10-26

"""
from alembic import op

revision = "ac1h2i3s4t5y"
down_revision = "ac0a1c2t3v4y"
branch_labels = None
depends_on = None

SINCE = "now() - interval '90 days'"
SERVER = r"substring(a.details from 'server=([0-9a-f-]{36})')"
TOOL_ID = r"substring(a.details from 'tool=([0-9a-f-]{36})')"
TOOL_NAME = r"substring(a.details from 'tool=''([^'']+)''')"
TEMPLATE = r"substring(a.details from 'template_id=([0-9a-f-]{36})')"


def _add(select_sql: str, once: bool = False) -> None:
    """Insert the lines *select_sql* yields: (org_id, actor_id, event_type,
    target_type, target_id, target_name, agent_id, summary, meta, at).
    *once*: skip a target that already has a line of that kind."""
    guard = ("WHERE NOT EXISTS (SELECT 1 FROM activities x WHERE x.event_type = s.event_type "
             "AND x.target_id = s.target_id)") if once else ""
    op.execute(f"""
        INSERT INTO activities (id, org_id, actor_id, event_type, target_type, target_id, target_name,
                                agent_id, summary, metadata, created_at)
        SELECT gen_random_uuid()::text, s.org_id, s.actor_id, s.event_type, s.target_type, s.target_id,
               left(s.target_name, 200), s.agent_id, left(s.summary, 500),
               s.meta || '{{"from_records": true}}'::jsonb, s.at
        FROM ({select_sql}) AS s (org_id, actor_id, event_type, target_type, target_id, target_name,
                                  agent_id, summary, meta, at)
        {guard}
    """)


def upgrade() -> None:
    op.create_index("idx_activities_created", "activities", ["created_at"])

    # ── Agents ───────────────────────────────────────────────
    _add(f"""SELECT org_id, user_id AS actor_id, 'agent.created' AS event_type, 'agent' AS target_type,
                    id AS target_id, name AS target_name, id AS agent_id, 'created agent ' || name AS summary,
                    '{{}}'::jsonb AS meta, created_at AS at
             FROM agents WHERE created_at >= {SINCE}""", once=True)
    _add(f"""SELECT org_id, coalesce(deleted_by, user_id), 'agent.trashed', 'agent', id, name, id,
                    'moved agent ' || name || ' to the trash', '{{}}'::jsonb, deleted_at
             FROM agents
             WHERE deleted_at >= {SINCE} AND (deleted_by IS NULL OR deleted_by IN (SELECT id FROM users))""",
         once=True)
    _add(f"""SELECT org_id, coalesce(deleted_by, user_id), 'agent.purged', 'agent', id, name, id,
                    'deleted agent ' || name || ' for good', '{{}}'::jsonb, purged_at
             FROM agents
             WHERE purged_at >= {SINCE} AND purged_at < deleted_at + interval '29 days'
               AND (deleted_by IS NULL OR deleted_by IN (SELECT id FROM users))""", once=True)
    # A version row keeps what an agent was before a save made the next one.
    _add(f"""SELECT NULL, g.user_id, 'agent.updated', 'agent', g.id, g.name, g.id,
                    'saved agent ' || g.name || ' as version ' || (v.version + 1),
                    jsonb_build_object('version', v.version + 1), v.created_at
             FROM agent_versions v JOIN agents g ON g.id = v.agent_id
             WHERE g.org_id IS NULL AND v.created_at >= {SINCE}""")
    _add(f"""SELECT g.org_id, o.user_id, 'agent.optimized', 'agent', g.id, g.name, g.id,
                    'applied an Auto-Optimize revision to ' || g.name || ' as version ' || o.applied_version,
                    jsonb_build_object('version', o.applied_version, 'optimization_id', o.id),
                    coalesce(o.completed_at, o.created_at)
             FROM agent_optimizations o JOIN agents g ON g.id = o.agent_id
             WHERE o.status = 'applied' AND o.applied_version IS NOT NULL
               AND coalesce(o.completed_at, o.created_at) >= {SINCE}""")
    _add(f"""SELECT g.org_id, e.user_id, 'eval.finished', 'eval', e.id, coalesce(su.name, 'eval'), g.id,
                    'tested ' || g.name || ' with ' || coalesce(su.name, 'an eval') || ': '
                        || coalesce(e.passed, 0) || ' of ' || coalesce(e.total_cases, 0) || ' passed',
                    jsonb_build_object('status', e.status, 'passed', coalesce(e.passed, 0),
                                       'failed', coalesce(e.failed, 0), 'total', coalesce(e.total_cases, 0),
                                       'agent', g.name, 'suite_id', e.suite_id),
                    e.completed_at
             FROM eval_runs e JOIN agents g ON g.id = e.agent_id LEFT JOIN eval_suites su ON su.id = e.suite_id
             WHERE e.draft IS NULL AND e.status IN ('completed', 'failed', 'partial')
               AND e.completed_at >= {SINCE}""", once=True)

    # ── Knowledge ────────────────────────────────────────────
    _add(f"""SELECT org_id, user_id, 'kb.created', 'knowledge_base', id, name, NULL,
                    'created knowledge base ' || name, '{{}}'::jsonb, created_at
             FROM knowledge_bases WHERE created_at >= {SINCE}""", once=True)
    _add(f"""SELECT k.org_id, d.user_id, 'kb.document_added', 'knowledge_base', k.id, k.name, NULL,
                    'added ' || d.filename || ' to ' || k.name,
                    jsonb_build_object('filename', d.filename, 'document_id', d.id), d.created_at
             FROM kb_documents d JOIN knowledge_bases k ON k.id = d.kb_id
             WHERE d.created_at >= {SINCE}""")
    _add(f"""SELECT k.org_id, d.user_id, 'kb.document_failed', 'knowledge_base', k.id, k.name, NULL,
                    d.filename || ' couldn''t be loaded into ' || k.name,
                    jsonb_build_object('filename', d.filename, 'document_id', d.id,
                                       'reason', left(coalesce(d.error_message, ''), 200)),
                    -- status_at was first filled in long after older documents failed
                    CASE WHEN d.status_at - d.created_at < interval '1 day' THEN d.status_at ELSE d.created_at END
             FROM kb_documents d JOIN knowledge_bases k ON k.id = d.kb_id
             WHERE d.status = 'error' AND d.created_at >= {SINCE}""")

    # ── Tools & connections ──────────────────────────────────
    _add(f"""SELECT org_id, user_id, 'custom_tool.created', 'custom_tool', id, coalesce(display_name, name), NULL,
                    'created custom tool ' || coalesce(display_name, name), '{{}}'::jsonb, created_at
             FROM custom_tools WHERE created_at >= {SINCE}""", once=True)
    _add(f"""SELECT t.org_id, a.user_id,
                    CASE a.action WHEN 'custom_tool.updated' THEN 'custom_tool.updated'
                                  WHEN 'custom_tool.deleted' THEN 'custom_tool.deleted'
                                  ELSE 'custom_tool.unattended' END,
                    'custom_tool', t.id, coalesce(t.display_name, t.name), NULL,
                    CASE a.action WHEN 'custom_tool.updated' THEN 'edited custom tool '
                                  WHEN 'custom_tool.deleted' THEN 'deleted custom tool '
                                  ELSE 'let run without asking: custom tool ' END || coalesce(t.display_name, t.name),
                    '{{}}'::jsonb, a.created_at
             FROM audit_logs a JOIN custom_tools t ON t.id = {TOOL_ID}
             WHERE a.action IN ('custom_tool.updated', 'custom_tool.deleted', 'custom_tool.runs_without_asking')
               AND a.created_at >= {SINCE}""")
    _add(f"""SELECT org_id, user_id, 'mcp.connected', 'mcp_server', id, name, NULL,
                    'connected MCP server ' || name, '{{}}'::jsonb, created_at
             FROM mcp_servers WHERE created_at >= {SINCE}""", once=True)
    _add(f"""SELECT m.org_id, a.user_id,
                    CASE a.action WHEN 'mcp_server.deleted' THEN 'mcp.removed'
                                  WHEN 'mcp_server.signed_in' THEN 'mcp.signed_in'
                                  WHEN 'mcp_server.signed_out' THEN 'mcp.signed_out'
                                  WHEN 'mcp_tool.approved' THEN 'mcp.tool_approved'
                                  ELSE 'mcp.tool_unattended' END,
                    'mcp_server', m.id, m.name, NULL,
                    CASE a.action WHEN 'mcp_server.deleted' THEN 'removed MCP server ' || m.name
                                  WHEN 'mcp_server.signed_in' THEN 'signed in to MCP server ' || m.name
                                  WHEN 'mcp_server.signed_out' THEN 'signed out of MCP server ' || m.name
                                  WHEN 'mcp_tool.approved' THEN 'approved ' || coalesce({TOOL_NAME}, 'a tool') || ' on ' || m.name
                                  ELSE 'let ' || coalesce({TOOL_NAME}, 'a tool') || ' on ' || m.name || ' run without asking' END,
                    CASE WHEN {TOOL_NAME} IS NULL THEN '{{}}'::jsonb ELSE jsonb_build_object('tool', {TOOL_NAME}) END,
                    a.created_at
             FROM audit_logs a JOIN mcp_servers m ON m.id = {SERVER}
             WHERE a.action IN ('mcp_server.deleted', 'mcp_server.signed_in', 'mcp_server.signed_out',
                                'mcp_tool.approved', 'mcp_tool.runs_without_asking')
               AND a.created_at >= {SINCE}""")

    # ── Keys & access ────────────────────────────────────────
    _add(f"""SELECT org_id, user_id, 'secret.created', 'secret', id, name, NULL,
                    'added the secret ' || name, '{{}}'::jsonb, created_at
             FROM secrets WHERE created_at >= {SINCE}""", once=True)
    _add(f"""SELECT org_id, user_id, 'api_key.created', 'api_key', id, name, NULL,
                    'made API key ' || name, jsonb_build_object('prefix', key_prefix), created_at
             FROM platform_api_keys WHERE created_at >= {SINCE}""", once=True)
    _add(f"""SELECT p.org_id, a.user_id, 'prompt.released', 'prompt', p.id, p.name, NULL,
                    'made a new version of prompt ' || p.name || ' live', '{{}}'::jsonb, a.created_at
             FROM audit_logs a JOIN prompt_templates p ON p.id = {TEMPLATE}
             WHERE a.action = 'prompt.released' AND a.created_at >= {SINCE}""")

    # ── Schedules & webhooks ─────────────────────────────────
    _add(f"""SELECT g.org_id, s.user_id, 'schedule.created', 'schedule', s.id,
                    coalesce(s.name, s.cron_expression), g.id,
                    'added schedule ' || coalesce(s.name, s.cron_expression) || ' of ' || g.name,
                    jsonb_build_object('agent', g.name, 'cron', s.cron_expression, 'timezone', s.timezone),
                    s.created_at
             FROM agent_schedules s JOIN agents g ON g.id = s.agent_id WHERE s.created_at >= {SINCE}""", once=True)
    _add(f"""SELECT g.org_id, w.user_id, 'webhook.enabled', 'webhook', w.id, g.name, g.id,
                    'turned on a webhook for ' || g.name, jsonb_build_object('agent', g.name), w.created_at
             FROM agent_webhooks w JOIN agents g ON g.id = w.agent_id WHERE w.created_at >= {SINCE}""", once=True)
    _add(f"""SELECT g.org_id, w.user_id, 'widget.created', 'widget', w.id, g.name, g.id,
                    'made a website widget for ' || g.name, jsonb_build_object('agent', g.name), w.created_at
             FROM agent_widgets w JOIN agents g ON g.id = w.agent_id WHERE w.created_at >= {SINCE}""", once=True)


def downgrade() -> None:
    op.execute("DELETE FROM activities WHERE metadata ? 'from_records'")
    op.drop_index("idx_activities_created", table_name="activities")
