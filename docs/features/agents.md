# Agents

## 1. Purpose

An **Agent** is the core reusable unit of work in AgentForge: a saved
configuration bundling everything needed to run a task end-to-end —
**system prompt**, **tool list** (built-in, custom, MCP), **model
preference** (auto or pinned), optional **knowledge base attachments**
and **memory** lookups, **schedule** (cron triggers), **approval rules**
for sensitive tools, and execution **guardrails** (`max_steps`,
`max_budget`, concurrency).

Agents are owned by a user or an organization, can be versioned, exported as
JSON, and cloned from templates or the marketplace. They are what the engine
(`backend/app/core/engine.py`) executes when a Run starts.

## 2. Anatomy of an agent

The `Agent` row is defined in `backend/app/models/agent.py:10`. Every field is
listed below.

| Field | Type | Default | Purpose |
| --- | --- | --- | --- |
| `id` | `str` (UUID) | generated | Primary key. |
| `user_id` | FK `users.id` | — | Owner. Cascade-deletes with the user. |
| `org_id` | FK `organizations.id` (nullable) | `NULL` | If set, the agent is org-owned and visible to assigned members. |
| `name` | `String(200)` | — | Human-readable label. |
| `description` | `Text` | `NULL` | Short summary shown in lists and the marketplace. |
| `system_prompt` | `Text` | — | The persona/instructions injected at the top of every run. |
| `model_preference` | `String(50)` | `"auto"` | LLM model id, or `"auto"` to let the router choose. See §3. |
| `tools` | `JSONB` (list of names) | `[]` | Tool slugs the agent is permitted to call. Resolved at run time. See §4. |
| `approval_config` | `JSONB` (nullable) | `NULL` | Human-in-the-loop config: `{enabled, tools, timeout_seconds}`. See §9. |
| `max_steps` | `Integer` | `10` | Maximum reasoning + tool-use steps per run before the engine aborts. |
| `max_budget` | `DECIMAL(10,4)` | `0.50` | Per-run cost ceiling in USD. The engine stops when projected cost exceeds this. |
| `is_active` | `Boolean` | `true` | `false` when its owner deleted it (see §11) or an admin turned it off. Runs and history stay. |
| `deleted_at` / `deleted_by` | `TIMESTAMP` / FK `users.id` (nullable) | `NULL` | When and by whom it was deleted; set only by a delete, cleared by a restore. See §11. |
| `purged_at` | `TIMESTAMP` (nullable) | `NULL` | When its memory was removed for good (30 days on, or "Delete now"). It can't be restored after. |
| `last_run_at` | `TIMESTAMP` (nullable) | `NULL` | When a run of it last finished; sorts the list by "Recently used". |
| `is_public` | `Boolean` | `false` | If `true`, the agent appears in the marketplace and is cloneable by anyone. See §7. |
| `clone_count` | `Integer` | `0` | Total times this agent has been cloned (atomic increment). |
| `avg_rating` | `Numeric(3,2)` | `0` | Cached average rating from reviews. Recomputed in `backend/app/api/v1/reviews.py:54`. |
| `review_count` | `Integer` | `0` | Cached number of reviews. |
| `version` | `Integer` | `1` | Monotonic counter incremented on every versioned edit. See §5. |
| `total_runs` | `Integer` | `0` | Lifetime run count, updated by the worker. |
| `success_rate` | `DECIMAL(5,2)` | `0` | Rolling success rate (0–100) updated by the worker. |
| `created_at` / `updated_at` | `TIMESTAMP` | `now()` | Audit timestamps. |

Concurrency limits and scheduled triggers are not stored on the `agents` row
— they live on the `schedules` table and in `app/core/rate_limit.py`. KB
attachments are linked through the KB API and resolved by the engine; memory
recall is implicit when memories exist for the owner.

## 3. Model preference

`model_preference` controls which LLM the engine picks. Resolution happens in
`backend/app/core/llm_router.py:204` (`select_model`).

- **`"auto"`** (default) — router chooses by tier and task. Free users get
  the cheapest eligible model (`backend/app/core/llm_router.py:244`); paid
  users get "balanced" for short tasks, "premium" for complex ones
  (heuristic, `backend/app/core/llm_router.py:248`).
- **Explicit id** (e.g. `"claude-opus-5-5"`) — honored when tier permits.
  Free users picking a non-free model are silently downgraded
  (`backend/app/core/llm_router.py:240`).
- **Vision fallback** — runs with images on a non-vision model fall back to
  the cheapest vision-capable option
  (`backend/app/core/llm_router.py:238`).

The selected model id is recorded on the Run row so the UI can show
"ran with X" even after the agent's preference changes.

## 4. Tool binding

`agent.tools` is a JSON list of tool slugs, e.g.
`["web_search", "calculator", "my_custom_http"]`. Tools resolve lazily at
run time, so an agent picks up updated custom-tool definitions without an
edit.

- **Validation on write** — `_validate_tools`
  (`backend/app/api/v1/agents.py:23`) fetches active tools via
  `get_active_tool_names(user_id)`
  (`backend/app/tools/registry.py:128`). Unknown or inactive slugs return
  `422 INVALID_TOOLS`.
- **Resolution at run time** — the engine calls
  `get_tools_async(agent.tools, user_id=run.user_id)`
  (`backend/app/tools/registry.py:307`, invoked at
  `backend/app/core/engine.py:246`), returning concrete `Tool` instances
  for built-ins (`app/tools/*.py`), custom tools
  (`custom_tool_executor.py`), and MCP-backed tools
  (`mcp_tool_executor.py`).
- **Empty list** — `tools=[]` is a pure reasoning agent; the engine skips
  the tool-use branch.

## 5. Versioning

Each time something a version keeps really changes, the agent's settings as
they were are saved in `agent_versions` and `agent.version` goes up by one.
A form saved unchanged keeps nothing. All writers — an edit, a restore, an
applied Auto-Optimize result — go through
`backend/app/core/agent_history.py`, which takes the agent's row first, so
saves at the same moment can't both keep "version N".

**What a version keeps**

| Kept | Where |
| --- | --- |
| `name`, `description`, `system_prompt`, `model_preference`, `tools`, `max_steps`, `max_budget`, `is_public`, `pipeline` (a multi-step agent's steps) | columns (`VERSIONED_FIELDS`, `backend/app/utils/query_helpers.py`) |
| `output_schema`, `collaboration_config`, `prompt_template_id`, `prompt_version_pinned`, `prompt_template_values` | `settings` JSONB (`SETTINGS_FIELDS`); `NULL` on versions saved before 2026-10-13, which say nothing about them |

**Not kept, on purpose:** guardrails and "ask before using a tool"
(`approval_config`) — going back to an older prompt must not quietly turn a
protection off. Run-time stats are not kept either.

The newest **50** versions of an agent are kept (`KEEP_VERSIONS`); older
ones are dropped as new ones are saved.

**Restore** (`POST /agents/{id}/versions/{n}/restore`, 20 per minute per user):

- keeps the agent as it is now as a version first, so a restore can be undone;
- never changes `is_public` — restoring does not publish or unpublish;
- brings back the fields the version kept; a version from before `settings`
  leaves those fields as they are;
- a multi-step agent's steps are checked again (the agents they name must
  still be usable) and the restore is refused if they are not;
- for a single agent, what the version names that no longer exists is left
  out and reported in `left_out` (words for the person): tools that are
  gone, agents it handed work to that can't be used for that any more, a
  Prompt Library template that is no longer available (the version's prompt
  text is used instead);
- "ask before using a tool" follows the restored tools;
- restoring to what the agent already is does nothing.

**Reading**

- `GET /versions` — cursor-paginated. Each row carries `changed`: the fields
  it changed against the version before it (`null` for the oldest kept).
  `meta.current_changed` (first page) is what the agent as it is now changed
  against the newest version.
- `GET /versions/{n}` — one version, with `settings`.
- `GET /versions/{n}/diff?compare_to=m` — `[{field, old, new}]` against the
  agent now, or against version `m`; only fields both sides kept.

UI: the **Versions** tab (`components/agent/VersionHistory.vue`) lists what
each version changed, compares a version with the agent now — prompt and
description line by line with unchanged stretches folded
(`utils/lineDiff.ts`), tools as what was taken out and put in, steps in
words — and tells the person what a restore had to leave out.

Tests: "Version history" in `backend/tests/test_pipeline_api_pg.py`.

## 6. Templates

`agent_templates` is a curated catalog of starter agents
(`backend/app/models/agent_template.py:11`). Templates carry `category` and
`icon` for UI presentation alongside the same config fields as an agent.

- `GET /templates` (`backend/app/api/v1/agent_templates.py:18`) — lists
  catalog; response cached for 1h by category.
- `POST /templates/{id}/clone`
  (`backend/app/api/v1/agent_templates.py:51`) — copies the template into a
  new `Agent` owned by the caller. Rate-limited to 10/minute
  (`backend/app/api/v1/agent_templates.py:63`). The clone is private and
  starts at version 1.

Templates are not user-editable; admins seed them.

## 7. Marketplace

`agent.is_public=true` lists an agent in `/marketplace`
(`backend/app/api/v1/marketplace.py`):

- `GET /marketplace` (`marketplace.py:44`) — paginated browse with search,
  model, and tool filters. Total counts cached 30s (`marketplace.py:93`).
- `GET /marketplace/{id}` — detail with creator name and aggregate stats.
- `POST /marketplace/{id}/clone` (`marketplace.py:144`) — copies the public
  agent into a new **private** agent owned by the caller, appends
  `" (Clone)"` to the name, and atomically increments `clone_count` on the
  source. Rate-limited to 10/minute.

### Reviews

Marketplace agents accept 1–5 star reviews with optional comment
(`backend/app/api/v1/reviews.py`). One review per user per agent, no
self-reviews. Insert/update/delete triggers `_refresh_agent_rating`
(`reviews.py:54`), which recomputes `avg_rating` and `review_count` on the
agent row in the same transaction.

- `POST /marketplace/{id}/reviews` — create
  (`backend/app/api/v1/reviews.py:176`).
- `PUT /marketplace/{id}/reviews/mine` — update your review.
- `DELETE /marketplace/{id}/reviews/mine` — delete it.
- `GET /marketplace/{id}/reviews` — paginated list.
- `GET /marketplace/{id}/reviews/summary` — average + 1–5 distribution
  histogram.
- `GET /marketplace/{id}/reviews/mine` — your own review (or `null`).

## 8. Import / export

Agents are portable across environments via a JSON payload containing only
configuration fields (no IDs, no run stats):

- `GET /agents/{id}/export` (`backend/app/api/v1/agents.py:273`) — returns
  `AgentExport` with `name, description, system_prompt, model_preference,
  tools, max_steps, max_budget, is_public`.
- `POST /agents/import` (`backend/app/api/v1/agents.py:293`) — delegates to
  `create_agent`, so tool validation and org-scoping rules apply.

Use this to promote agents from staging to production or to share configs
out-of-band (Git, Gist) without the marketplace.

## 9. Approval gates (human-in-the-loop)

When an agent's `approval_config` is set to
`{"enabled": true, "tools": [...], "timeout_seconds": 300}`, the engine
pauses before invoking any tool listed in `tools` and waits for a human
decision.

Implementation:

1. Engine resolves the approval set per step
   (`backend/app/core/engine.py:455`).
2. Matching tool calls go through `_wait_approval`
   (`backend/app/core/engine.py:543`), which inserts an `ApprovalRequest`
   and `Notification` in a **separate session** to keep engine state clean.
3. An `approval_needed` event is emitted on the run stream
   (`backend/app/core/engine.py:577`).
4. Engine subscribes to Redis `approval:{run_id}:{approval_id}` under
   `asyncio.timeout(timeout)`.
5. User calls `POST /approvals/{id}/decide`
   (`backend/app/api/v1/approvals.py:59`); handler updates the row and
   publishes the decision to Redis.
6. `APPROVED` → execute tool. `REJECTED` → record rejection and continue.
   Timeout → mark `EXPIRED`, continue with rejection.

The run's overall timeout is extended by `timeout_seconds * MAX_TOOL_CALLS`
when approvals are enabled (`backend/app/core/engine.py:618`).

```mermaid
sequenceDiagram
    participant LLM
    participant Engine
    participant DB
    participant Redis
    participant User

    LLM->>Engine: tool_use (send_email)
    Engine->>Engine: send_email in approval_tools?
    Engine->>DB: INSERT approval_request (PENDING)
    Engine->>DB: INSERT notification
    Engine-->>User: SSE "approval_needed"
    Engine->>Redis: SUBSCRIBE approval:{run}:{id}
    User->>Engine: POST /approvals/{id}/decide approve
    Engine->>DB: UPDATE approval_request APPROVED
    Engine->>Redis: PUBLISH "approved"
    Redis-->>Engine: message "approved"
    Engine->>Engine: execute tool
    Engine-->>LLM: tool_result
```

## 10. Org-level agents

Setting `org_id` makes an agent the organization's: it runs on its credits
and plan, and its tools, secrets and knowledge are the organization's. Who may
do what with it goes by **access levels** — use / automate / manage
(`backend/app/core/agent_access.py`): its owner and admins manage every agent
of the organization; anyone else has the level it is shared with them at; a
viewer at most *use*. Endpoints check with `get_owned_agent(..., need=…)`
(default: manage); lists use the same rule in SQL and say each agent's
`access`.

Create one with `org_agent: true` on `POST /agents` (not a viewer; a member
who makes it gets a *manage* share). Share it from its **Team** tab
(`POST /orgs/agents/{id}/assign {user_id, level}`). Everything else —
roles, sharing, approvals, runs, memory, API keys — is in
[`organizations.md`](organizations.md).

## 11. Deleting and restoring

`DELETE /agents/{id}` puts the agent in its owner's **Recently deleted**
for 30 days (`backend/app/core/agent_trash.py`). It **never drops the row**:
runs reference it (`ON DELETE CASCADE`), and versions and reviews stay valid.
The delete is refused while the agent is a step of another agent
(`409 AGENT_IS_A_STEP`).

**What deleting does:**
- sets `is_active=false`, `deleted_at` and `deleted_by`;
- pauses its active schedules (`paused_reason = "agent_deleted"`), so none of them shows "active" while it can't run;
- its trigger URLs, website widget and MCP / A2A stop answering, because they only serve active agents;
- keeps its memory, knowledge bases, sharing, webhooks, widget settings and runs.

**Restoring** (`POST /agents/{id}/restore`) brings it back as it was:
- it turns back on only the schedules the delete paused, from their next time;
- runs missed while it was deleted aren't made up;
- the response says how many schedules came back (`schedules_resumed`) and whether its Prompt Library prompt was deleted meanwhile (`prompt_missing`);
- in an organization, an `agent.restored` activity is recorded.

**Purging:**
- a daily job (`purge_deleted_agents`, 04:23 UTC) removes the memory of agents deleted 30+ days ago and sets `purged_at`;
- **Delete now** does the same at once: `DELETE /agents/{id}?now=true`, or `POST /agents/{id}/purge` from the trash;
- after that the agent can't be restored.
- Restore and purge each claim the agent with one conditional `UPDATE`, so they can't both win.

**Who:**
- whoever would *manage* the agent if it were active may list, restore or purge it;
- for them, `GET /agents/{id}` answers **`410 AGENT_DELETED`** with when, by whom, and until when it can be restored;
- anyone else gets `404`;
- agents deleted before the trash existed (no `deleted_at`) aren't offered.

**Admins** (`/admin/agents`):
- the status shows **Deleted by owner** (still restorable) or **Deleted for good**;
- turning on an agent in its owner's trash is the same as their restore;
- turning on one deleted for good is refused (`409 AGENT_DELETED_FOR_GOOD`);
- an admin turning an agent off isn't a delete: it doesn't go to anyone's trash.

### In the app

- **Agents list:**
  - each card's "⋯" → Delete opens a dialog that says what stops: schedules that pause, trigger URL, widget, people it's shared with;
  - the dialog offers "Delete it for good now";
  - after deleting, a toast offers **Undo** for 10 seconds.
- **Recently deleted** (link under the list, `/agents?view=deleted`): Restore, or Delete now, with the days left for each.
- **A deleted agent's own page:** says it was deleted, by whom, and until when, with a Restore button.

## 12. The Agents screens

- **List (`/agents`):**
  - filters live in the URL: `q`, `model`, `tool`, `space` (`personal` or an organization id), `sort`;
  - `sort` is **Recently used** (default, by last run, then created), Newest, Name or Most runs;
  - a card shows the model (or its number of steps), whose it is, its tools, "N failed this week", and "Last run X · Y% of N runs";
  - a card's "⋯" (for its managers) has Edit, Duplicate and Delete.
- **Duplicate:**
  - copies the settings and knowledge bases, in the same space;
  - doesn't copy memory, runs, schedules, webhooks, widget, sharing or Connect;
  - an organization member who duplicates an organization's agent manages the copy.
- **An agent's page (`/agents/{id}`):**
  - its managers land on **Overview**: runs in the last 7 days and how many failed, its last run, its latest eval, recent errors, and what it has (instructions, model, tools, knowledge, schedules, webhooks, widget, sharing, Gallery, agents that use it as a step), each opening its tab;
  - people it's only shared with to use land on **Run**, which lists its five latest runs;
  - groups with something on (Automate, Improve) open by themselves, and Schedules / Knowledge / Steps show a count.
- **Configuration:**
  - a contents list jumps to each section;
  - a bar fixed at the bottom says whether there are unsaved changes, with Discard, Test before saving and Save;
  - leaving the page with unsaved changes asks first.
- **Dashboard:** "Your agents" shows the five most recently used, with their last run and success rate.
- **Monitoring** (`GET /analytics/agents/{id}?period=7|30|90`):
  - counts the same runs as Overview: its own, not eval runs and not runs as a step of another agent (those two are counted apart: `eval_runs`, `step_runs`);
  - its managers see everyone's runs, others their own (`scope`);
  - shows runs, failed (errors and time-outs, as a share of *finished* runs), typical time (median, with the 95th percentile) and cost;
  - one stacked bar chart of runs per day (succeeded / failed / cancelled or not finished), cost per day, and recent errors (a cancelled run isn't one) with a link to all its failed runs;
  - a day with no finished run has no success rate (`null`), not 0%.
- **Alerts:**
  - **run alerts** — when one of *your* runs (yours, or your schedules') fails, runs out of time or finishes, by in-app, email or browser push;
  - by default only failures and time-outs; a success alert is opt-in, and each toggle saves only itself;
  - says when email is off for the account (Settings → Notifications), and whether push is on in this browser, with **Allow in this browser**;
  - **alert rules** on this agent (Pro): see `alerts.md`.

## 13. API reference

### `/agents` (`backend/app/api/v1/agents.py`)

| Method | Path | Description |
| --- | --- | --- |
| GET | `/agents` | Cursor-paginated list (personal + visible org agents). `search`, `model`, `tool`, `space`, `sort` (`newest` — the API default — / `recent` / `name` / `runs`). Each agent has `last_run_at` and `recent_failed`. |
| POST | `/agents` | Create. `org_agent: true` makes it org-owned. |
| GET | `/agents/{id}` | Fetch one. `410 AGENT_DELETED` if it's in the trash and you may restore it. |
| PUT | `/agents/{id}` | Update; snapshots versioned fields. |
| DELETE | `/agents/{id}` | Into the trash for 30 days; `?now=true` deletes it for good. See §11. |
| GET | `/agents/deleted` | Deleted agents you can still restore. |
| POST | `/agents/{id}/restore` | Restore one from the trash. |
| POST | `/agents/{id}/purge` | Delete one in the trash for good. |
| GET | `/agents/{id}/overview` | What it has, how it's doing, and what deleting it stops (managers). |
| POST | `/agents/{id}/duplicate` | Make a copy (settings and knowledge only). |
| GET | `/agents/{id}/export` | Export portable JSON. |
| POST | `/agents/import` | Import from exported JSON. |

### `/agents/{id}/versions` (`backend/app/api/v1/agent_versions.py`)

| Method | Path | Description |
| --- | --- | --- |
| GET | `/versions` | List snapshots. |
| GET | `/versions/{n}` | Fetch snapshot. |
| POST | `/versions/{n}/restore` | Restore to version n. |
| GET | `/versions/{n}/diff?compare_to=m` | Field-level diff. |

### `/templates` (`backend/app/api/v1/agent_templates.py`)

| Method | Path | Description |
| --- | --- | --- |
| GET | `/templates?category=` | List curated templates. |
| POST | `/templates/{id}/clone` | Clone into a personal agent. |

### `/marketplace` (`backend/app/api/v1/marketplace.py`)

| Method | Path | Description |
| --- | --- | --- |
| GET | `/marketplace` | Browse public agents. |
| GET | `/marketplace/{id}` | Detail with creator + stats. |
| POST | `/marketplace/{id}/clone` | Clone a public agent (private copy). |

### `/marketplace/{id}/reviews` (`backend/app/api/v1/reviews.py`)

| Method | Path | Description |
| --- | --- | --- |
| GET | `/reviews` | List reviews. |
| GET | `/reviews/summary` | Average + 1–5 distribution. |
| GET | `/reviews/mine` | Your review (or `null`). |
| POST | `/reviews` | Create (one per user). |
| PUT | `/reviews/mine` | Update yours. |
| DELETE | `/reviews/mine` | Delete yours. |

### `/approvals` (`backend/app/api/v1/approvals.py`)

| Method | Path | Description |
| --- | --- | --- |
| GET | `/approvals?status_filter=` | List your approval requests. |
| GET | `/approvals/count` | Count pending requests. |
| POST | `/approvals/{id}/decide` | Approve or reject a pending tool call. |

### Sharing an organization's agent (`backend/app/api/v1/orgs.py`)

By whoever manages the agent; the organization is the agent's.

| Method | Path | Description |
| --- | --- | --- |
| GET | `/orgs/agents/{agent_id}/assignments` | Who it is shared with, at what level, by whom — and the organization's members. |
| POST | `/orgs/agents/{agent_id}/assign` | Share at a level (`use` / `automate` / `manage`), or change it. |
| DELETE | `/orgs/agents/{agent_id}/assign/{user_id}` | Stop sharing (their unattended runs stop). |

## 14. End-to-end workflow

```mermaid
flowchart TD
    A[User: POST /agents<br/>create v1] --> B[Agent row<br/>version=1]
    B --> C[User: PUT /agents/{id}<br/>edit system_prompt]
    C --> D[AgentVersion v1 snapshot]
    C --> E[Agent row<br/>version=2]
    E --> F[User: POST /versions/1/restore]
    F --> G[AgentVersion v2 snapshot]
    F --> H[Agent row<br/>version=3<br/>fields = v1]
    H --> I[User: GET /agents/{id}/export]
    I --> J[Portable JSON]
    J --> K[Another user: POST /agents/import]
    K --> L[New Agent v1<br/>owned by importer]
    E --> M[User: PATCH is_public=true]
    M --> N[Appears in /marketplace]
    N --> O[Third party: POST<br/>/marketplace/{id}/clone]
    O --> P[Cloned Agent<br/>is_public=false<br/>owned by cloner]
```

The same agent can also be the target of approval gates (§9), sharing in
an organization (§10), or a delete and restore (§11) — all of which preserve the
versioned history.
