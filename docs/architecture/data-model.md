# AgentForge — Data Model

## 1. Overview

AgentForge persists all state in a single Postgres primary, accessed from the FastAPI backend via async SQLAlchemy 2.0 (`Mapped` / `mapped_column`, async sessions). Schema is owned by Alembic — every change lands as a versioned migration under `backend/alembic/versions/` and is applied at deploy time before the API starts. The model layer lives under `backend/app/models/` (one file per logical aggregate; ~50 tables grouped into ~13 domains).

## 2. Domain groupings

| Domain | Tables |
| --- | --- |
| Identity & Auth | `users`, `oauth_accounts`, `user_api_keys` |
| Multi-tenant | `organizations`, `org_members`, `org_invitations`, `org_activities` |
| Agents | `agents`, `agent_versions`, `agent_templates`, `agent_assignments`, `agent_knowledge_bases`, `agent_memories`, `agent_examples` (Learned Examples, pgvector embedding), `agent_schedules`, `agent_webhooks`, `agent_widgets` |
| Runs & Tasks | `runs`, `batch_runs`, `batch_run_items`, `chat_sessions`, `chat_messages`, `workflows`, `workflow_runs`, `ab_tests`, `ab_test_variants`, `ab_test_runs` |
| Tools | `tools`, `custom_tools`, `mcp_servers`, `mcp_server_tools`, `secrets` |
| Knowledge (RAG) | `knowledge_bases`, `kb_documents`, `kb_chunks` (text + pgvector embedding + generated full-text `search_tsv`) |
| AI catalog | `ai_models`, `model_lifecycle_events` |
| Billing | `credit_transactions` |
| Notifications | `notifications`, `notification_settings`, `usage_alerts`, `alert_rules`, `alert_events` |
| Audit | `audit_logs`, `admin_audit_logs` |
| Approval | `approval_requests` |
| Reviews | `reviews` |
| Platform integration | `platform_api_keys`, `platform_key_webhooks`, `webhook_deliveries` |

## 3. Core ER diagram

Restricted to the hot-path entities — full graph would be unreadable. Auxiliary tables (audit, notifications, etc.) hang off `users`, `agents`, or `runs` with the same shape as those shown here.

```mermaid
erDiagram
    users ||--o{ organizations : owns
    users ||--o{ org_members : "joins via"
    organizations ||--o{ org_members : has
    organizations ||--o{ org_invitations : issues
    users ||--o{ agents : creates
    organizations ||--o{ agents : "scopes (org_id, SET NULL)"
    users ||--o{ runs : triggers
    agents ||--o{ runs : executes
    agents ||--o{ chat_sessions : "is talked to in"
    users ||--o{ chat_sessions : owns
    chat_sessions ||--o{ chat_messages : contains
    runs ||--o{ chat_messages : "may back (SET NULL)"
    agents ||--o{ agent_knowledge_bases : uses
    knowledge_bases ||--o{ agent_knowledge_bases : "linked to"
    knowledge_bases ||--o{ kb_documents : contains
    kb_documents ||--o{ kb_chunks : "split into"
    users ||--o{ knowledge_bases : owns
    agents }o--o{ tools : "selected by name in JSONB"
    ai_models ||--o{ runs : "model_used (string ref)"

    users {
      string id PK
      string email UK
      int credits
      string active_org_id FK
    }
    organizations {
      string id PK
      string slug UK
      string owner_id FK
    }
    agents {
      string id PK
      string user_id FK
      string org_id FK
      string system_prompt
      jsonb tools
    }
    runs {
      string id PK
      string agent_id FK
      string user_id FK
      string status
      jsonb steps
      int credits_used
    }
    chat_messages {
      string id PK
      string session_id FK
      string run_id FK
      int sequence
      string role
    }
```

## 4. Key tables — deep dive

### `users` — `backend/app/models/user.py:10`

- **PK**: `id` (UUID string).
- **Key columns**: `email` (unique), `password_hash` (nullable — OAuth users have none), `tier`, `credits` (default 150 free-tier grant), `oauth_provider` / `oauth_provider_id`, `active_org_id` (pointer to the currently selected org), `stripe_customer_id` / `stripe_subscription_id`, `totp_secret` / `totp_enabled` / `backup_codes` (JSONB), `is_admin`, `is_active`.
- **Indexes**: unique partial `ix_users_oauth_provider` on `(oauth_provider, oauth_provider_id)` filtered to non-NULL; `idx_users_tier`; implicit unique on `email`.
- **Constraints**: `CheckConstraint("credits >= 0")` to defend against double-spend regressions.
- **Lifecycle**: hard-delete model — soft-disable via `is_active=false`. Deleting a user cascades into nearly every owned table (agents, runs, sessions, KBs, secrets, ...).

### `organizations` — `backend/app/models/organization.py:9`

- **PK**: `id` (UUID).
- **Key columns**: `name`, `slug` (unique), `owner_id` → `users.id` (`ondelete=CASCADE`), `credits` separate from user credits, `tier` (default `business`), `stripe_*` fields, `is_active`.
- **Indexes**: unique on `slug`; `idx_organizations_owner_id`; partial `idx_organizations_active` on `created_at` filtered to `is_active = true`.
- **Constraints**: `CheckConstraint("credits >= 0")`.
- **Lifecycle**: deleting the owner cascades the org. Org deletion cascades members, invitations, activities; nullifies `agents.org_id`, `users.active_org_id`, `knowledge_bases.org_id` (`SET NULL`).

### `agents` — `backend/app/models/agent.py:10`

- **PK**: `id` (UUID).
- **Key columns**: `user_id` (CASCADE), `org_id` (SET NULL — agent survives the org being deleted), `system_prompt` (text, required), `model_preference` (defaults to `auto` for routing), `tools` (JSONB array of selected tool names), `approval_config` (JSONB), `max_steps`, `max_budget` (DECIMAL 10,4), `is_public` / `clone_count` / `avg_rating` / `review_count` for marketplace, `version`, denormalised `total_runs` / `success_rate`.
- **Indexes**: partial composites optimised for the dashboard list: `idx_agents_user_active`, `idx_agents_user_created` (both filtered `is_active = true`), `idx_agents_public_active` for the marketplace feed, plus `idx_agents_model_preference`.
- **Lifecycle**: soft-deactivated via `is_active`. Hard delete cascades to runs, sessions, versions, schedules, webhooks, widgets, assignments, KB-links, memories, A/B tests, reviews, notification settings, alert rules.

### `runs` — `backend/app/models/run.py:22`

- **PK**: `id`. Append-only ledger of agent executions.
- **Key columns**: `agent_id` (CASCADE), `user_id` (CASCADE), `task` (the prompt), `status` (`pending|running|success|error|timeout` — see `RunStatus` enum class), `result`, `error_message`, `steps` (JSONB timeline), `total_tokens`, `total_cost` (DECIMAL 10,6), `credits_used`, `model_used`, `duration_ms`, `timeout_at`, `started_at`, `completed_at`, optional `schedule_id` / `workflow_run_id` provenance (both SET NULL), `debug_mode`, `attachments` (JSONB), `rating` (SmallInteger 1-5, nullable).
- **Indexes**: heavy index footprint — descending `idx_runs_agent` and `idx_runs_user` on `created_at`; partial `idx_runs_status` and `idx_runs_user_status` filtered to active states only (keeps the index tiny); partial indexes on `schedule_id`, `workflow_run_id`, `completed_at`, and on rated runs.
- **Lifecycle**: never updated after terminal; downstream `credit_transactions.run_id`, `chat_messages.run_id`, `notifications.run_id`, `webhook_deliveries.run_id` all `SET NULL` so the audit trail keeps the FK history.

### `chat_messages` — `backend/app/models/chat.py:43`

- **PK**: `id`.
- **Key columns**: `session_id` (CASCADE), `sequence` (per-session monotonic int — ordering key), `role` (`user|assistant|system` via `ChatMessageRole`), `content` (text), `run_id` (SET NULL — the assistant turn references the Run that produced it), `attachments` (JSONB), `tokens`, `cost`, `error`.
- **Indexes**: composite `idx_chat_messages_session_seq` on `(session_id, sequence)` — the canonical pagination key; `idx_chat_messages_run` for run-to-message lookups.
- **Lifecycle**: hard-deleted with the session. Rollups (`message_count`, `total_tokens`, `total_cost`, `last_message_at`) live on `chat_sessions` to avoid JOIN+aggregate on every list render.

### `ai_models` — `backend/app/models/ai_model.py:10`

- **PK**: `id`. Admin-managed catalogue of LLMs available for selection.
- **Key columns**: `model_id` (unique provider key, e.g. `claude-opus-5-5`), `display_name`, `provider`, `input_price` / `output_price` ($ per 1M tokens), `credit_cost`, `is_free_tier`, capability flags (`supports_tools`, `supports_vision`, `supports_streaming`), `context_window`, `max_output_tokens`, UI metadata (`icon`, `color`), `is_active`, `needs_pricing` (set when the weekly poll discovers a new model — admin must price it before users see it), `sort_order`.
- **Indexes**: partial `idx_ai_models_active_provider` and `idx_ai_models_active_tier`, both filtered `is_active = true`.
- **Lifecycle**: soft-delete via `is_active`. New models inserted by the catalog-poll task land with `needs_pricing=true, is_active=false` so they cannot be picked accidentally.

### `agent_widgets` — `backend/app/models/agent_widget.py:12`

- **PK**: `id`. Embeddable chat-widget configuration for an agent.
- **Key columns**: `agent_id` (CASCADE), `user_id` (CASCADE), `widget_key` (unique opaque token used in the embed snippet), `is_active`, `allowed_domains` (JSONB array — CORS allow-list), `config` (JSONB blob — theme, greeting, position, etc.), denormalised `total_conversations` and `last_conversation_at`.
- **Indexes**: unique on `widget_key`; composite `idx_widgets_agent_user`; partial `idx_widgets_active` on `widget_key` filtered to active rows (the public-facing widget lookup).
- **Lifecycle**: hard-delete with agent. `widget_key` rotation requires creating a new row — the public embed contract is the key itself.

## 5. Cascade rules

Pulled directly from `ondelete=` clauses in each model. Read this as "deleting a row of `<owner>` triggers ...".

- **User deletion** (`users.id`):
  - **CASCADE**: `oauth_accounts`, `user_api_keys`, `org_members`, `agents`, `runs`, `chat_sessions`, `chat_messages` (via session), `knowledge_bases`, `kb_documents`, `secrets`, `custom_tools`, `mcp_servers`, `workflows`, `workflow_runs`, `ab_tests`, `agent_schedules`, `agent_webhooks`, `agent_widgets`, `agent_assignments`, `agent_memories` (via agent), `agent_examples` (via agent; `run_id` SET NULL), `reviews`, `notifications`, `notification_settings`, `usage_alerts`, `alert_rules`, `alert_events`, `audit_logs`, `admin_audit_logs`, `approval_requests`, `platform_api_keys`, `platform_key_webhooks`, `org_activities`, `credit_transactions`, `batch_runs`, organizations they own.
  - **SET NULL**: `org_invitations.invited_by`.
- **Organization deletion**: CASCADE on `org_members`, `org_invitations`, `org_activities`, `secrets` (with org scope). SET NULL on `agents.org_id`, `knowledge_bases.org_id`, `custom_tools.org_id`, `mcp_servers.org_id`, `credit_transactions.org_id`, `users.active_org_id`.
- **Agent deletion**: CASCADE on `runs`, `chat_sessions`, `agent_versions`, `agent_assignments`, `agent_knowledge_bases`, `agent_memories`, `agent_schedules`, `agent_webhooks`, `agent_widgets`, `ab_tests`, `notification_settings`, `alert_rules`, `approval_requests`, `reviews`. SET NULL on `notifications.agent_id`, `alert_events.agent_id`.
- **Run deletion**: CASCADE on `approval_requests`. SET NULL on `chat_messages.run_id`, `credit_transactions.run_id`, `notifications.run_id`, `webhook_deliveries.run_id`, `batch_run_items.run_id`, `ab_test_runs.run_id`, `agent_memories.run_id`, `runs.schedule_id`, `runs.workflow_run_id`. The SET NULL pattern preserves audit history when the source run is purged.
- **Knowledge base deletion**: CASCADE on `kb_documents`, `kb_chunks`, `agent_knowledge_bases`. KBs are soft-deleted in the app, so the API also deletes the KB's `kb_chunks` explicitly.
- **KB document deletion**: CASCADE on `kb_chunks` (vectors go with the document).
- **MCP server deletion**: CASCADE on `mcp_server_tools`.
- **Workflow deletion**: CASCADE on `workflow_runs`.
- **A/B test deletion**: CASCADE on `ab_test_variants`, `ab_test_runs`.
- **Platform API key deletion**: CASCADE on `platform_key_webhooks`.
- **Agent webhook deletion**: CASCADE on `webhook_deliveries`.
- **Alert rule deletion**: CASCADE on `alert_events`.
- **Batch run deletion**: CASCADE on `batch_run_items`.

## 6. Soft-delete pattern

AgentForge does **not** use a `deleted_at` timestamp anywhere. Soft delete is consistently modelled as a boolean flag (`is_active`, occasionally `is_enabled`), and queries filter on it via partial indexes. Tables that follow this pattern:

- `users.is_active`, `users.is_verified` — `backend/app/models/user.py:46-48`
- `organizations.is_active` — `backend/app/models/organization.py:26`
- `agents.is_active` — `backend/app/models/agent.py:36`
- `ai_models.is_active` — `backend/app/models/ai_model.py:51`
- `knowledge_bases.is_active` — `backend/app/models/knowledge_base.py:24`
- `tools.is_active` — `backend/app/models/tool.py:26`
- `custom_tools.is_active` — `backend/app/models/custom_tool.py:40`
- `mcp_servers.is_active`, `mcp_server_tools.is_enabled` — `backend/app/models/mcp_server.py`
- `agent_schedules.is_active`, `agent_webhooks.is_active`, `agent_widgets.is_active`
- `workflows.is_active`, `alert_rules.is_active`, `usage_alerts` (per-channel toggles)
- `user_api_keys.is_active`, `platform_api_keys.is_active`, `platform_key_webhooks.is_active`, `secrets.is_active`

Everything else hard-deletes: `runs`, `chat_messages` / `chat_sessions`, `notifications`, `audit_logs`, `admin_audit_logs`, `credit_transactions`, `org_activities`, `webhook_deliveries`, `model_lifecycle_events`, `kb_documents` / `kb_chunks`, all `ab_test_*` / `batch_run_*` / `workflow_runs` rows, `alert_events`, `org_members` / `org_invitations`, `oauth_accounts`. Many of these are append-only event ledgers where deletion only happens via parent CASCADE or retention jobs.

## 7. JSON columns

All JSON columns use Postgres `JSONB`. Notable shapes:

- **`agents.tools`** — array of tool name strings, e.g. `["web_search", "http_request"]`. Resolved at run time against `tools` / `custom_tools` / `mcp_server_tools`.
- **`agents.approval_config`** — optional dict describing which tool calls require human approval.
- **`agent_versions.tools`** — frozen snapshot of `agents.tools` per version.
- **`runs.steps`** — chronological array of step records (thoughts, tool calls, tool results, model deltas). The primary debug/replay payload.
- **`runs.attachments`** — array of file/image descriptors attached to the initiating task.
- **`workflows.steps`** — array of workflow node definitions; indexed with a GIN `jsonb_path_ops` index (`idx_workflows_steps_gin`) for path lookups.
- **`chat_messages.attachments`** — same shape as `runs.attachments`, per message.
- **`agent_webhooks.events`** — array of event names (defaults to `["success","error","timeout"]`).
- **`agent_widgets.allowed_domains`** — array of allowed origin strings; **`agent_widgets.config`** — UI/behaviour dict.
- **`tools.input_schema`** / **`custom_tools.input_schema`** / **`mcp_server_tools.input_schema`** — JSON Schema for tool arguments.
- **`custom_tools.headers_template` / `body_template` / `query_params_template`** — Jinja-style templated HTTP request parts.
- **`mcp_servers.headers`** — static HTTP headers added to MCP calls.
- **`ab_tests.task_attachments`** — `MutableDict` mapping task index → attachment list.
- **`platform_api_keys.scopes`**, **`platform_key_webhooks.events`** — string arrays.
- **`users.backup_codes`** — array of hashed TOTP recovery codes.
- **`agent_memories.metadata`**, **`org_activities.metadata`**, **`model_lifecycle_events.details`** — open-ended event/context dicts.

## 8. Index strategy

Two patterns recur and matter most in prod:

**Partial indexes** keep hot indexes tiny by excluding cold rows. Examples:

- `idx_runs_status` and `idx_runs_user_status` filtered to `status IN ('pending','running')` — the scheduler / dashboard "active runs" queries scan a fraction of the table.
- `idx_agents_user_active`, `idx_agents_user_created` filtered to `is_active = true`.
- `idx_agents_public_active` filtered to `is_public = true AND is_active = true` — marketplace feed.
- `idx_schedules_next_run` on `next_run_at` where `is_active = true` — the cron scanner.
- `idx_approvals_user_pending` where `status = 'pending'`.
- `idx_notifications_user_unread` where `is_read = false`.
- `idx_credit_transactions_reference` unique partial — enforces idempotency only when a `reference_id` is set.
- `idx_ai_models_active_provider`, `idx_ai_models_active_tier` filtered to active.
- `idx_widgets_active`, `idx_webhooks_trigger_active`, `idx_platform_api_keys_user_active` — public lookups.
- `ix_users_oauth_provider` unique partial on `(oauth_provider, oauth_provider_id)` where non-NULL.

**Composite indexes** ordered to match dashboard queries:

- `idx_runs_agent (agent_id, created_at DESC)` and `idx_runs_user (user_id, created_at DESC)` — list pages.
- `idx_chat_messages_session_seq (session_id, sequence)` — the message paging key.
- `idx_chat_sessions_user_recency (user_id, last_message_at)` — sidebar ordering.
- `idx_credit_transactions_user_type_created` — filtered billing history.
- `idx_alert_events_user_created_id (user_id, created_at, id)` — keyset pagination.
- `idx_ab_test_runs_test_task (test_id, task_index)` — variant comparison grid.
- `idx_org_activities_org_created (org_id, created_at)` — team activity feed.

**Specialty indexes**:

- `idx_workflows_steps_gin` is a GIN index on JSONB using `jsonb_path_ops` — supports `@>` containment queries against the workflow graph.
- Unique constraints double as lookup indexes on natural keys: `users.email`, `organizations.slug`, `ai_models.model_id`, `agent_webhooks.trigger_token`, `agent_widgets.widget_key`, `platform_api_keys.hashed_key`, `(server_id,name)` on MCP tools, `(user_id,name)` on custom tools, `(org_id,user_id)` on org members, `(agent_id,user_id)` on reviews and notification settings.

## 9. Migrations

All schema changes flow through Alembic. The migrations directory is `backend/alembic/versions/` (~68 revisions today). **No schema change ships without a migration** — direct DDL against the database is forbidden; even seed-data tweaks (e.g. tool descriptions, prompt templates) are done in revisions so prod replays them deterministically.

Recent revisions worth noting:

- **`m3d4l5r6f7r8_refresh_ai_model_catalog.py`** — refreshes the seeded `ai_models` rows to the current provider catalogue (renames, deprecations, pricing updates).
- **`n1p2r3i4c5e6_add_needs_pricing_flag.py`** — adds `ai_models.needs_pricing` so the weekly catalog-poll task can insert new models without exposing them to users until an admin sets pricing.
- **`e1v2e3n4t5l6_model_lifecycle_events_table.py`** — creates `model_lifecycle_events`, the structured audit trail for the model-lifecycle Celery tasks (run started/completed, fetch failed, threshold aborted, model deprecated, model new detected).

Other revisions that established the cross-cutting patterns documented above: `59f0f15444ca_add_cascade_delete_to_run_and_workflow_*` (cascade hygiene), `a3b7c9d1e2f4_add_composite_indexes`, `c3d4e5f6a7b8_add_missing_indexes_audit`, `f7g8h9i0j1k2_optimize_workflow_indexes`, `i1n2d3x4s5p6_sprint1_index_tuning`, and `i3j4k5l6m7n8_encrypt_auth_config_add_org_idx`.

Workflow for any model edit: change the SQLAlchemy class, run `alembic revision --autogenerate -m "..."`, review the generated diff (autogenerate misses index predicates and check constraints — add them manually), test locally, ship.
