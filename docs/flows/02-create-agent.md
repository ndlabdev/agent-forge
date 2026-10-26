# Create Agent

## Purpose

An "agent" in AgentForge is a configured persona that bundles a name, system
prompt, model preference, allowed tools, step/budget caps, optional knowledge
bases, optional schedules, and optional human-in-the-loop approval gates. The
creation flow is the gateway feature for almost every other capability — runs,
chat sessions, schedules, batch runs, workflows, marketplace publishing all
hang off the agent row. This document walks the end-to-end UI → API → DB
sequence and the optional attach-after-create extensions (knowledge bases,
schedules, approval gates).

## Actors

- **User** — authenticated, on the agents pages
- **Frontend** — `/agents`, `/agents/new`, `/agents/{id}` (Knowledge tab,
  Schedule tab)
- **Backend** — `/api/v1/agents`, `/api/v1/agents/{id}/knowledge-bases`,
  `/api/v1/agents/{id}/schedules`
- **Postgres** — `agents`, `agent_versions`, `agent_knowledge_bases`,
  `agent_schedules`, `activities` tables
- **Tools registry** — DB-backed `tools` table + per-user `custom_tools`,
  read via `get_active_tool_names`

---

## Happy path

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant UI as /agents/new (Vue)
    participant API as POST /agents
    participant DB as Postgres
    participant TR as Tools registry

    U->>UI: Click "+ New agent"
    U->>UI: Fill name, system_prompt, pick model, toggle tools
    UI->>UI: Validate with Valibot (AgentCreate schema)
    UI->>API: POST /api/v1/agents {name, system_prompt, model_preference, tools, max_steps, max_budget}
    API->>TR: get_active_tool_names(user_id=...)
    TR-->>API: ["web_search", "http_get", "kb_search", ...]
    API->>API: Validate body.tools ⊆ active_tools (422 if not)
    API->>DB: INSERT agents (..., version=1, is_active=true)
    DB-->>API: agent row
    API-->>UI: 201 {data: AgentOut}
    UI-->>U: Navigate to /agents/{id}

    opt Attach knowledge base(s)
        U->>UI: Knowledge tab -> select KBs
        UI->>API: PUT /agents/{id}/knowledge-bases {kb_ids: [...]}
        API->>DB: DELETE agent_knowledge_bases WHERE agent_id=?
        API->>DB: INSERT agent_knowledge_bases (one per kb_id)
    end

    opt Create schedule
        U->>UI: Schedule tab -> "+ Add schedule"
        UI->>API: POST /agents/{id}/schedules {cron, task, timezone}
        API->>DB: INSERT agent_schedules (position=max+1, is_active=true)
    end
```

## Step-by-step narrative

**Form submission.** The UI is a single page (`pages/agents/new.vue`) backed
by `useCreateAgentMutation` (`queries/useAgents.ts:36`). Client-side
validation is Valibot — name length, prompt non-empty, model is a known
identifier, tools is an array of strings, max_steps ≤ 50, max_budget ≤ $5.
Tools are rendered as a multi-select populated from `GET /tools` (the same
table the backend validates against), so under normal conditions the
client-side selection is already a subset of the active tools.

**API validation.** The endpoint dispatches through `require_scope("agents:
write")` which both authenticates the request (rejecting on missing/expired
JWT) and enforces that personal-key callers have the `agents:write` scope.
`_validate_tools` (`agents.py:23`) re-derives the active tool set in the
session — both shared built-in tools (`get_active_tool_names`) and the
caller's `custom_tools` rows — so a stale frontend that references a tool the
admin just deactivated fails fast with 422 `INVALID_TOOLS` rather than
producing an agent that breaks at first run.

**Org binding.** If the request includes `org_agent=true` the backend calls
`get_active_org` to resolve the caller's active organisation. When found, the
new row's `org_id` column is set so the agent is visible to other org members
and runs are billed from the org credit pool. If the user isn't currently a
member of any org but checked the box, the endpoint 400s with `NOT_IN_ORG`.

**Insert.** A single `INSERT` writes the agent with `version=1`,
`is_active=true`, and the supplied fields. We don't snapshot version 1 into
`agent_versions` at create time — the table is conceptually "history of
changes", and the live row IS version 1. The first snapshot happens on the
next `PUT /agents/{id}` that mutates a versioned field (`agents.py:201`
`VERSIONED_FIELDS` covers system_prompt, model_preference, tools, max_steps,
max_budget). With it, an `activities` row is written
(`event_type=agent.created`) in the agent's space — the organization's, or
its maker's own — for the Activity page (docs/features/activity.md).

**Optional follow-ups.**

- *Knowledge bases.* `PUT /agents/{id}/knowledge-bases` accepts the entire
  desired set of KB IDs and does delete-then-insert in a single transaction.
  All IDs must be owned by the caller; otherwise the endpoint 422s with
  `INVALID_KB_IDS` and the list of offenders. The cap is implicit in the
  user's KB tier limit (see flow 05).
- *Schedules.* `POST /agents/{id}/schedules` (`schedules.py:94`) takes a cron
  expression, a task string, and a timezone. The backend caps per-agent
  schedule count and assigns the next available `position` so the UI can
  display schedules in a deterministic order. Celery Beat picks up active
  rows at the cron boundary and enqueues `run_agent_task` against the
  agent's owner.
- *Approval gates.* Enabling approvals isn't a separate endpoint — it's a
  flag on the agent (`requires_approval_for: ["email_send", ...]`). When the
  engine prepares a tool call against a gated tool, it inserts an
  `approval_requests` row and pauses the run until a reviewer hits `POST
  /approvals/{id}/decide`.

## Files involved

- Backend create: `backend/app/api/v1/agents.py:128`
- Tool validation: `backend/app/api/v1/agents.py:23`,
  `backend/app/tools/registry.py` (`get_active_tool_names`)
- Versioning helper: `backend/app/api/v1/agents.py:201`,
  `backend/app/utils/query_helpers.py` (`VERSIONED_FIELDS`)
- Org activity: `backend/app/utils/activity.py` (`record_activity`)
- KB attach: `backend/app/api/v1/knowledge_bases.py:452` (`assign_kbs`)
- Schedule create: `backend/app/api/v1/schedules.py:94`
- Frontend page: `frontend/app/pages/agents/new.vue`
- Frontend mutation: `frontend/app/queries/useAgents.ts:36`
  (`useCreateAgentMutation`)
- Frontend validation schema: `frontend/app/validations/` (Valibot)

## Error paths

- **Validation 422** — name too long, tools array contains a string that
  isn't an active tool. UI surfaces inline field errors.
- **Tool deactivated since the page loaded** — backend returns 422
  `INVALID_TOOLS`; the UI catches and shows a toast suggesting reload to
  refresh the tool list.
- **Not in org but `org_agent=true`** — 400 `NOT_IN_ORG`. UI hides the
  "Make org agent" toggle if the user has no active org, so this is rare.
- **Concurrent name collision** — name has no unique constraint, so creating
  two agents named "Researcher" succeeds. By design — agents are addressed
  by ID.
- **KB not found / not owned** — `PUT /agents/{id}/knowledge-bases` 422s
  with `INVALID_KB_IDS` listing the bad IDs. Frontend filters its own KB
  selector to owned KBs, so this typically only fires on stale state.
- **Schedule cron invalid** — Pydantic validator on `ScheduleCreate` rejects
  with 422 listing the failing field.

## Observability

- Logs: `agent_created` is not explicitly logged by the create endpoint
  (audit comes from `activities`). Grep the `activities` table for
  `event_type='agent.created'` to find org-visible creations. For personal
  agents, the only audit trail is the row's `created_at`.
- Metrics: agent create traffic shows in the `http_requests_total` Prometheus
  counter labelled by route and status. The 422 rate on `POST /agents`
  highlights drift between the client-side tool list and the active-tools
  registry — investigate by diffing `tools` table activations against
  recently-cached client builds.
- Database: `SELECT count(*), is_active FROM agents GROUP BY is_active` for
  health; `agent_versions` row count per agent is a rough proxy for how
  often a config is being iterated.
