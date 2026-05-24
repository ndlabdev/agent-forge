# AgentForge API Reference

Consolidated reference for every REST and WebSocket endpoint exposed by the
AgentForge backend. Routes are grouped by router file. For request and
response schemas, consult the Pydantic models referenced in the corresponding
source file (`backend/app/api/v1/<router>.py`) or the auto-generated OpenAPI
spec at `/api/v1/developer/openapi.json` (developer-API subset only).

## Conventions

### Base URL

- **Public / user API**: `/api/v1`
- **Admin API**: `/api/v1/admin` (requires `is_admin` on the JWT user)
- **Widget public surface**: `/api/v1/widget` (no JWT, widget-key gated)
- **Webhook trigger**: `/api/v1/webhooks/{token}/trigger` (no JWT, token gated)
- **Stripe webhook**: `/api/v1/billing/webhook` (no JWT, signature gated)

### Auth header

- Bearer JWT in `Authorization: Bearer <access_token>` for the user API.
- Cookies (`refresh_token`, HttpOnly + SameSite) are used **only** by the
  `/auth/refresh` endpoint. Cookie-based refresh additionally requires the
  custom header `X-Requested-With` (any value) as a CSRF guard. Machine
  clients can post the refresh token in the JSON body instead.
- Platform API keys: `X-API-Key: af_live_...` — equivalent to a JWT for
  developer integrations. The set of endpoints reachable with an API key is
  whatever has `require_scope(...)` matching the key's scopes (see
  `backend/app/api/deps.py`); the user-facing OpenAPI subset is published at
  `/developer/openapi.json`.

### WebSocket auth

Browsers cannot set custom headers on a WebSocket handshake. Two channels
are accepted:

1. **Preferred** — `Sec-WebSocket-Protocol: bearer.<JWT>` (selected protocol
   is echoed back on accept).
2. **Legacy** — `?token=<JWT>` query string (logged to access logs and
   referers; avoid for new integrations).

The origin header must be present and in `ALLOWED_ORIGINS`. Token JTI
blacklist and per-user revocation are checked before accept. Codes used on
WS close:

| Code | Meaning |
| ---- | ------- |
| 4400 | Bad request / malformed path |
| 4401 | Missing or invalid token |
| 4403 | Origin not allowed |
| 4404 | Resource (run / session / widget) not found |
| 4429 | WS rate limit exceeded (20 connects / min / user) |
| 1001 | Idle / server timeout |
| 1011 | Internal error |

### Error envelope

Errors are returned as `{"detail": {"code": "STRING_CODE", "message": "..."}}`
with the appropriate HTTP status. The `code` is stable; the `message` may
change. Free-form `HTTPException(detail="...")` is used for a handful of
tier-gating errors and is treated by clients as a plain string.

Status code conventions:

| Code | Meaning |
| ---- | ------- |
| 200  | OK (read or update) |
| 201  | Created |
| 204  | No content (successful delete) |
| 400  | Bad request (validation, state mismatch) |
| 401  | Unauthenticated |
| 402  | Payment required (insufficient credits) |
| 403  | Forbidden (tier gate, ownership, RBAC) |
| 404  | Not found |
| 409  | Conflict (duplicate name, already exists, race) |
| 413  | Payload too large (upload size) |
| 422  | Validation error (file type, schema) |
| 429  | Rate limit / concurrent limit |
| 500  | Internal error |
| 503  | Service unavailable (Stripe not configured, etc.) |

### Pagination

Two styles in use — see each endpoint's parameter list for which applies:

- **Cursor** (preferred): `?cursor=<opaque>&limit=N`. Cursors are
  base64-encoded `(created_at, id)` tuples produced by the previous page's
  response (`meta.next_cursor`). Used by agents, runs, marketplace, KB,
  notifications, webhooks deliveries, alert events, audit logs, org
  activities, fine-tune rated runs, agent versions, marketplace reviews,
  chat messages (variant: `before_sequence`).
- **Page / limit** (offset): `?page=N&limit=M`. Used by schedules, billing
  transactions, and some admin list endpoints. Slower for large tables —
  reserved for small result sets.

### Rate limits

Limits use a sliding window keyed by user, IP, or API key. Exceeding a limit
returns `429`. Selected values (defined in
`backend/app/core/rate_limit.py`):

| Endpoint group | Limit | Window |
| -------------- | ----- | ------ |
| `POST /auth/login` | 5 | 15 min (per IP) |
| `POST /auth/register` | 3 | 1 h (per IP) |
| `POST /auth/refresh` | 10 | 15 min (per IP) |
| `POST /auth/forgot-password` | 3 | 1 h (per IP) |
| `POST /auth/reset-password` | 5 | 1 h (per IP) |
| `POST /auth/verify-email` | 5 | 15 min (per IP) |
| `POST /auth/resend-verification` | 3 | 1 h (per user) |
| `POST /auth/google/callback`, `/auth/github/callback` | 10 | 15 min (per IP) |
| `POST /auth/set-password` | 3 | 1 h (per user) |
| `POST /auth/2fa/verify`, `/2fa/verify-backup` | 5 | 15 min (per IP) |
| `POST /auth/2fa/setup`, `/2fa/confirm`, `/2fa/disable`, `/2fa/backup-codes` | 5 | 1 h (per user) |
| `POST /users/me/change-password` | 5 | 15 min (per user) |
| `POST /users/me/test-email` | 3 | 1 h (per user) |
| Run create (`POST /agents/{id}/run`, `/run/upload`, `/runs/{id}/rerun`, `/workflows/{id}/run`, `POST /chat/sessions/{id}/messages`) | 10 | 60 s (per user) |
| Sandbox (`POST /agents/{id}/sandbox`) | 3 | 1 h (per user) |
| Template clone, marketplace clone, review create | 10–20 | 60–3600 s |
| `POST /billing/checkout`, `/subscribe`, `/org/*` | 5 | 60 s (per user) |
| Stripe portal | 5 | 5 min (per user) |
| API-key create (BYOK, platform), webhook regen | 20 / 5 | 1 h (per user) |
| Custom-tool create / test | 10 / 10 | 1 h / 60 s (per user) |
| KB create / upload | 10 / 20 | 1 h (per user) |
| MCP create / discover / test / update / delete / toggle | 5–30 | 60–3600 s |
| Secret create | 30 | 1 h (per user) |
| Org create | 5 | 1 h (per user) |
| Org invite, accept | 10 / 10 | 1 h / 15 min (per user) |
| Fine-tune job / cancel / apply | 3 / 5 / 5 | 1 h (per user) |
| Dataset CRUD + runs | 10–20 | 1 h (per user) |
| Rated-runs list | 30 | 60 s (per user) |
| Run rating | 30 | 60 s (per user) |
| A/B test create / start / cancel / delete / upload | 5–30 | 1 h (per user) |
| Webhook create / delete (platform key) | 10 / 20 | 1 h (per user) |
| Webhook trigger (`POST /webhooks/{token}/trigger`) | 10 | 60 s (per token) |
| Widget chat | 10 (per widget+IP) and 120 (per widget owner) | 60 s |
| WebSocket connects | 20 | 60 s (per user) |
| Platform key stats | 30 | 60 s (per user) |
| Platform API key requests | per-key scoped value | 60 s |
| Model lifecycle triggers (`admin/ai-models/lifecycle/*`) | small admin-only window |

### Idempotency

- **Stripe webhook** — duplicate `checkout.session.completed` and
  `invoice.paid` events are short-circuited by checking
  `credit_transactions.reference_id` (unique).
- **Run dispatch** — `runs.id` is a UUID; chat and upload paths
  pre-generate IDs so file storage paths and DB rows agree. There is no
  client-supplied `Idempotency-Key` header for run creation; clients should
  not retry a `POST .../run` without first checking the previous response.
- All other mutations are non-idempotent in the HTTP sense; callers
  re-trying a `POST` may create duplicates.

---

## Public API (v1)

### auth (`/api/v1/auth`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| POST | `/register` | none | Create account; sends verification email; issues tokens |
| POST | `/login` | none | Email+password login; returns tokens or 2FA challenge |
| POST | `/refresh` | refresh cookie or body token | Rotate access+refresh token pair |
| POST | `/logout` | user | Revoke refresh token and blacklist current access token |
| POST | `/verify-email` | none | Confirm email with the link token |
| POST | `/resend-verification` | user | Re-send the verification email |
| POST | `/forgot-password` | none | Send password-reset link (constant-time response) |
| POST | `/reset-password` | none | Set new password via reset token; revokes all sessions |
| POST | `/set-password` | user | Set password on OAuth-only account (requires TOTP if 2FA on) |
| GET  | `/google` | none | Redirect to Google OAuth consent screen |
| POST | `/google/callback` | none | Exchange Google code, upsert user, issue tokens |
| GET  | `/github` | none | Redirect to GitHub OAuth consent screen |
| POST | `/github/callback` | none | Exchange GitHub code, upsert user, issue tokens |

### two_factor (`/api/v1/auth`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| POST | `/2fa/setup` | user | Generate TOTP secret + QR code (requires current password) |
| POST | `/2fa/confirm` | user | Confirm TOTP setup and receive backup codes |
| POST | `/2fa/disable` | user | Disable 2FA (requires password) |
| POST | `/2fa/backup-codes` | user | Regenerate backup codes (requires password) |
| POST | `/2fa/verify` | 2FA session | Complete login with TOTP code |
| POST | `/2fa/verify-backup` | 2FA session | Complete login with a one-time backup code |

### users (`/api/v1/users`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET   | `/me` | user | Get current user profile (incl. OAuth providers) |
| PATCH | `/me` | user | Update name and notification preferences |
| POST  | `/me/change-password` | user | Change password (current required); revokes sessions |
| GET   | `/me/quotas` | user | Current credits, concurrent-run usage, agent/schedule counts |
| POST  | `/me/test-email` | user | Send a test email to the account address |
| POST  | `/me/revoke-sessions` | user | Revoke all refresh tokens |
| DELETE| `/me` | user | Permanently delete the account (cascade) |

### agents (`/api/v1/agents`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET    | `` | user `agents:read` | List agents (cursor, search, model+tool filter) |
| POST   | `` | user `agents:write` | Create an agent (validates tool names) |
| GET    | `/{agent_id}` | user `agents:read` | Get agent by ID |
| PUT    | `/{agent_id}` | user `agents:write` | Update agent; snapshots versioned fields |
| DELETE | `/{agent_id}` | user `agents:write` | Soft-delete agent (blocks if in active workflow) |
| GET    | `/{agent_id}/export` | user `agents:read` | Export agent config as portable JSON |
| POST   | `/import` | user `agents:write` | Import an exported agent JSON |

### agent_versions (`/api/v1/agents`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET  | `/{agent_id}/versions` | user | List version history (cursor) |
| GET  | `/{agent_id}/versions/{version_number}` | user | Get a snapshot |
| POST | `/{agent_id}/versions/{version_number}/restore` | user | Restore agent to a past version (snapshots current first) |
| GET  | `/{agent_id}/versions/{version_number}/diff` | user | Diff against current or another version |

### agent_templates (`/api/v1/templates`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET  | `` | user | List templates (cached 1 h) |
| POST | `/{template_id}/clone` | user | Create an agent from a template |

### marketplace (`/api/v1/marketplace`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET  | `` | user | Browse public agents (cursor, search, model+tool filter) |
| GET  | `/{agent_id}` | user | View public agent detail |
| POST | `/{agent_id}/clone` | user | Clone a public agent into your account |

### reviews (`/api/v1/marketplace`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET    | `/{agent_id}/reviews` | user | List reviews (cursor) |
| GET    | `/{agent_id}/reviews/summary` | user | Aggregate rating + distribution |
| GET    | `/{agent_id}/reviews/mine` | user | Get current user's review (nullable) |
| POST   | `/{agent_id}/reviews` | user | Create a review (one per user, not your own agent) |
| PUT    | `/{agent_id}/reviews/mine` | user | Update your review (rating change triggers recompute) |
| DELETE | `/{agent_id}/reviews/mine` | user | Delete your review |

### runs (`/api/v1/agents` + `/api/v1/runs`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| POST | `/agents/{agent_id}/run` | user `runs:create` | Start a run (JSON task) |
| POST | `/agents/{agent_id}/run/upload` | user `runs:create` | Start a run with multipart file attachments |
| POST | `/agents/{agent_id}/sandbox` | user | Start a playground run (no credits, no DB row, cheapest model) |
| GET  | `/agents/{agent_id}/sandbox/remaining` | user | Remaining sandbox quota in current window |
| GET  | `/runs` | user `runs:read` | List runs (cursor, filters by agent/status/model/date) |
| GET  | `/runs/{run_id}` | user `runs:read` | Get run details |
| GET  | `/runs/{run_id}/trace` | user | Debug trace (debug-mode runs only; secrets redacted) |
| POST | `/runs/{run_id}/rerun` | user `runs:create` | Re-run a failed or timed-out run |
| PATCH| `/runs/{run_id}/rating` | user | Thumbs up/down a completed run |
| GET  | `/runs/{run_id}/export` | user `runs:read` | Download as Markdown or JSON |
| WS   | `/runs/{run_id}/ws` | user (subprotocol or `?token`) | Stream engine events for an in-flight run |
| WS   | `/runs/sandbox/{sandbox_run_id}/ws` | user | Stream sandbox engine events |

### chat (`/api/v1/agents` + `/api/v1/chat`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| POST   | `/agents/{agent_id}/chat/sessions` | user `chat:create` | Create a chat session |
| GET    | `/agents/{agent_id}/chat/sessions` | user `chat:read` | List sessions for an agent (cursor) |
| GET    | `/chat/sessions/{session_id}` | user `chat:read` | Get session detail with most recent messages |
| PATCH  | `/chat/sessions/{session_id}` | user `chat:update` | Rename a session |
| DELETE | `/chat/sessions/{session_id}` | user `chat:delete` | Delete a session |
| GET    | `/chat/sessions/{session_id}/messages` | user `chat:read` | Paginate messages (cursor: `before_sequence`) |
| POST   | `/chat/sessions/{session_id}/messages` | user `runs:create` | Send a user message and trigger assistant response |
| POST   | `/chat/sessions/{session_id}/messages/upload` | user `runs:create` | Send a message with file attachments |
| WS     | `/chat/sessions/{session_id}/ws/{run_id}` | user | Stream the assistant run for one message |

### workflows (`/api/v1/workflows` + `/api/v1/workflow-runs`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET    | `/workflows` | user `workflows:read` | List workflows |
| POST   | `/workflows` | user `workflows:write` | Create a workflow (validates referenced agents) |
| GET    | `/workflows/{workflow_id}` | user `workflows:read` | Get workflow |
| PUT    | `/workflows/{workflow_id}` | user `workflows:write` | Update steps |
| DELETE | `/workflows/{workflow_id}` | user `workflows:write` | Soft-delete workflow |
| POST   | `/workflows/{workflow_id}/run` | user `workflows:run` | Start a workflow run (credit + concurrency preflight) |
| GET    | `/workflows/{workflow_id}/runs` | user `workflows:read` | List runs for a workflow |
| GET    | `/workflow-runs/{workflow_run_id}` | user `workflows:read` | Detail incl. child agent runs |
| WS     | `/workflow-runs/{workflow_run_id}/ws` | user (`?token` only) | Stream workflow progress events |

### schedules (`/api/v1/agents`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET    | `/{agent_id}/schedules` | user `schedules:read` | List schedules (page+limit; max 5/agent) |
| POST   | `/{agent_id}/schedules` | user `schedules:write` | Create a schedule (cron + timezone) |
| PATCH  | `/{agent_id}/schedules/reorder` | user `schedules:write` | Reorder schedules by ID array |
| PUT    | `/{agent_id}/schedules/{schedule_id}` | user `schedules:write` | Update a schedule (recomputes next_run) |
| DELETE | `/{agent_id}/schedules/{schedule_id}` | user `schedules:write` | Delete schedule |
| PATCH  | `/{agent_id}/schedules/{schedule_id}/toggle` | user `schedules:write` | Pause or resume |

### memories (`/api/v1/agents`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET    | `/{agent_id}/memories` | user | List agent memory entries (cursor) |
| DELETE | `/{agent_id}/memories/{memory_id}` | user | Delete one memory (also from ChromaDB) |
| DELETE | `/{agent_id}/memories` | user | Drop all memory for the agent |

### tools (`/api/v1/tools`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `` | user | List active tools (built-in + user custom + MCP) for UI |

### custom_tools (`/api/v1/custom-tools`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET    | `` | user | List user/org custom tools (paid tiers) |
| POST   | `` | user | Create custom HTTP tool (name, schema, URL template, auth) |
| GET    | `/{tool_id}` | user | Get a custom tool |
| PUT    | `/{tool_id}` | user (owner) | Update a custom tool |
| DELETE | `/{tool_id}` | user (owner) | Soft-delete |
| POST   | `/{tool_id}/test` | user | Execute against test payload; returns parsed HTTP response |

### mcp_servers (`/api/v1/mcp-servers`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET    | `` | user | List MCP servers visible to user |
| POST   | `` | user (paid) | Register an MCP server (SSRF-checked URL) |
| GET    | `/{server_id}` | user | Server detail with tool list |
| PATCH  | `/{server_id}` | user (owner) | Update server config |
| DELETE | `/{server_id}` | user (owner) | Soft-delete |
| POST   | `/{server_id}/discover` | user | Re-discover tools (sync `mcp_server_tools`) |
| POST   | `/{server_id}/test` | user | Probe connectivity, return capabilities |
| PATCH  | `/{server_id}/tools/{tool_id}` | user (owner) | Enable/disable a discovered tool |

### knowledge_bases (`/api/v1/knowledge-bases` + `/api/v1/agents`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET    | `/knowledge-bases` | user `kb:read` | List KBs (cursor, search, sort, has_documents) |
| POST   | `/knowledge-bases` | user `kb:write` | Create a KB (tier-gated count) |
| GET    | `/knowledge-bases/{kb_id}` | user `kb:read` | Get KB detail |
| PUT    | `/knowledge-bases/{kb_id}` | user `kb:write` | Update name/description |
| DELETE | `/knowledge-bases/{kb_id}` | user `kb:write` | Soft-delete; async cleanup of files+ChromaDB |
| POST   | `/knowledge-bases/{kb_id}/documents` | user `kb:write` | Upload a document (MIME+ext checked, size-capped) |
| GET    | `/knowledge-bases/{kb_id}/documents` | user `kb:read` | List documents in a KB |
| DELETE | `/knowledge-bases/{kb_id}/documents/{doc_id}` | user `kb:write` | Delete a document |
| PUT    | `/agents/{agent_id}/knowledge-bases` | user `kb:write` | Replace agent KB assignments |
| GET    | `/agents/{agent_id}/knowledge-bases` | user `kb:read` | List KBs assigned to an agent |

### orgs (`/api/v1/orgs`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| POST   | `` | user | Create an organization (auto-switch active) |
| DELETE | `` | org owner | Soft-delete the active org |
| GET    | `/mine` | user | List orgs the user belongs to (with role) |
| GET    | `/current` | user | Get active org |
| POST   | `/{org_id}/switch` | user | Switch active org |
| POST   | `/deselect` | user | Clear active org (back to personal) |
| POST   | `/leave` | user | Leave the active org (owner cannot leave) |
| POST   | `/invitations` | org owner | Invite a user by email |
| GET    | `/invitations` | org owner | List pending invitations |
| POST   | `/invitations/{token}/accept` | user | Accept an invitation by token |
| GET    | `/members` | org owner | List org members |
| DELETE | `/members/{user_id}` | org owner | Remove a member |
| GET    | `/roles` | user | List role definitions and the permission catalog |
| PATCH  | `/members/{user_id}/role` | org owner | Change a member's role |
| POST   | `/agents/{agent_id}/assign` | org owner | Assign an org-owned agent to a member |
| DELETE | `/agents/{agent_id}/assign/{user_id}` | org owner | Unassign |
| GET    | `/agents/{agent_id}/assignments` | org owner | List members assigned to an agent |

### notifications (`/api/v1/notifications`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET   | `` | user | List notifications (cursor + unread filter) |
| GET   | `/unread-count` | user | Count of unread items |
| PATCH | `/read-all` | user | Mark every notification read |
| PATCH | `/{notification_id}/read` | user | Mark a single notification read |

### notification_settings (`/api/v1/agents`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `/{agent_id}/notification-settings` | user | Get per-agent notification settings |
| PUT | `/{agent_id}/notification-settings` | user | Update per-agent settings (upsert) |

### billing (`/api/v1/billing`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| POST | `/checkout` | user | Stripe Checkout session for a credit pack (user) |
| POST | `/subscribe` | user | Stripe Checkout for a subscription (user) |
| POST | `/portal` | user | Stripe billing portal session (user) |
| GET  | `/subscription` | user | Current subscription state |
| POST | `/org/checkout` | org owner | Credit pack for the org |
| POST | `/org/subscribe` | org owner | Subscription for the org |
| POST | `/org/portal` | org owner | Stripe portal for the org |
| GET  | `/org/subscription` | org owner | Org subscription state |
| POST | `/webhook` | Stripe signature | Stripe event ingest (idempotent via `reference_id`) |
| GET  | `/transactions` | user | Credit transaction log (page+limit) |

### api_keys (`/api/v1/api-keys`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET    | `` | user | List BYOK provider keys |
| POST   | `` | user | Add a BYOK key (encrypted at rest) |
| DELETE | `/{key_id}` | user | Delete a BYOK key |
| PATCH  | `/{key_id}/toggle` | user | Enable/disable a BYOK key |

### usage_alerts (`/api/v1/usage-alerts`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `` | user | Get usage-alert settings + current monthly spend |
| PUT | `` | user | Update usage-alert settings |

### alert_rules (`/api/v1/alerts`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET    | `/rules` | user | List alert rules |
| POST   | `/rules` | user (paid) | Create alert rule |
| GET    | `/rules/{rule_id}` | user | Get rule |
| PATCH  | `/rules/{rule_id}` | user | Update rule |
| DELETE | `/rules/{rule_id}` | user | Delete rule |
| GET    | `/events` | user | List triggered alert events (cursor) |
| GET    | `/stats` | user | Counts: total/active rules, events in last 24 h |

### ab_testing (`/api/v1/agents`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| POST   | `/{agent_id}/ab-tests` | user (paid) | Create an A/B test (variants × tasks) |
| GET    | `/{agent_id}/ab-tests` | user | List A/B tests |
| GET    | `/{agent_id}/ab-tests/{test_id}` | user | Detail with variants and tasks |
| GET    | `/{agent_id}/ab-tests/{test_id}/runs` | user | List per-variant/task runs |
| POST   | `/{agent_id}/ab-tests/{test_id}/start` | user | Kick off the test (Celery) |
| POST   | `/{agent_id}/ab-tests/{test_id}/cancel` | user | Cancel a running test |
| POST   | `/{agent_id}/ab-tests/{test_id}/upload` | user | Attach files to a task |
| DELETE | `/{agent_id}/ab-tests/{test_id}/tasks/{task_index}/files/{file_id}` | user | Remove an uploaded file |
| DELETE | `/{agent_id}/ab-tests/{test_id}` | user | Delete an A/B test |
| WS     | `/{agent_id}/ab-tests/{test_id}/ws` | user (`?token`) | Stream test progress |

### fine_tuning (`/api/v1/agents`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| POST   | `/{agent_id}/fine-tune/datasets` | user (business) | Create a dataset |
| GET    | `/{agent_id}/fine-tune/datasets` | user | List datasets |
| GET    | `/{agent_id}/fine-tune/datasets/{dataset_id}` | user | Get dataset |
| PATCH  | `/{agent_id}/fine-tune/datasets/{dataset_id}` | user | Update dataset |
| DELETE | `/{agent_id}/fine-tune/datasets/{dataset_id}` | user | Delete dataset |
| POST   | `/{agent_id}/fine-tune/datasets/{dataset_id}/runs` | user | Add positively-rated runs to dataset |
| GET    | `/{agent_id}/fine-tune/datasets/{dataset_id}/runs` | user | List runs in dataset |
| DELETE | `/{agent_id}/fine-tune/datasets/{dataset_id}/runs/{run_id}` | user | Remove a run from dataset |
| GET    | `/{agent_id}/fine-tune/rated-runs` | user | List positively-rated runs (cursor) for dataset building |
| POST   | `/{agent_id}/fine-tune/jobs` | user (business + OpenAI BYOK) | Start a fine-tune job |
| GET    | `/{agent_id}/fine-tune/jobs` | user | List jobs |
| GET    | `/{agent_id}/fine-tune/jobs/{job_id}` | user | Get job |
| POST   | `/{agent_id}/fine-tune/jobs/{job_id}/cancel` | user | Cancel a running job (also at OpenAI) |
| POST   | `/{agent_id}/fine-tune/jobs/{job_id}/apply` | user | Apply succeeded model to agent |

### batch_runs (`/api/v1/agents` + `/api/v1/batch-runs`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| POST | `/agents/{agent_id}/batch-runs/estimate` | user | Estimate credits for a batch |
| POST | `/agents/{agent_id}/batch-runs` | user | Create + dispatch a batch (Celery) |
| GET  | `/batch-runs` | user | List batches (optional `agent_id` filter) |
| GET  | `/batch-runs/{batch_id}` | user | Detail incl. per-item results |
| POST | `/batch-runs/{batch_id}/cancel` | user | Cancel remaining items |
| GET  | `/batch-runs/{batch_id}/export` | user | Export full results as JSON |

### widgets (`/api/v1/agents` + `/api/v1/widget`)

Authenticated management surface:

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET    | `/agents/{agent_id}/widget` | user | Get widget config (nullable) |
| POST   | `/agents/{agent_id}/widget` | user | Create or update widget (issues `widget_key`) |
| PATCH  | `/agents/{agent_id}/widget` | user | Partial update |
| DELETE | `/agents/{agent_id}/widget` | user | Delete widget |
| POST   | `/agents/{agent_id}/widget/regenerate-key` | user | Rotate the public widget key |

Public surface (no JWT — widget-key gated, IP rate-limited, origin checked):

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET  | `/widget/{widget_key}/config` | public | Public config (agent name, theme) |
| POST | `/widget/{widget_key}/chat` | widget-key | Send a message; spawns a run on the owner's account |
| WS   | `/widget/{widget_key}/ws/{run_id}` | widget-key | Stream the widget run |
| GET  | `/widget/embed.js` | public | Embed bootstrap script |
| GET  | `/widget/embed/{widget_key}` | public | Embed HTML shell |

### analytics (`/api/v1/analytics`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `/overview` | user | Aggregate run metrics + previous-period comparison (cached 60 s) |
| GET | `/error-trends` | user | Daily error rate and category breakdown |
| GET | `/cost-trends` | user | Daily cost and token spend |
| GET | `/model-comparison` | user | Per-model run count, success rate, latency, cost |
| GET | `/agents/{agent_id}` | user | Per-agent analytics (daily series, recent errors) |
| GET | `/scheduled-vs-manual` | user | Scheduled-trigger vs manual-trigger comparison |

### audit_logs (`/api/v1/audit-logs`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `` | user | List the current user's security events (cursor) |

### org_activities (`/api/v1/org-activities`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `` | user (in org) | Activity feed for the active organization (cursor, event/target filters) |

### secrets (`/api/v1/secrets`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET    | `` | user | List user + active-org secrets (values redacted) |
| POST   | `` | user | Create a secret (encrypted at rest; name unique within scope) |
| PATCH  | `/{secret_id}` | user | Update value/description |
| DELETE | `/{secret_id}` | user | Delete a secret |
| PATCH  | `/{secret_id}/toggle` | user | Enable/disable |

### platform_keys (`/api/v1/platform-keys`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET    | `` | user | List platform API keys |
| POST   | `` | user (paid) | Create a key (plain key returned **once**) |
| GET    | `/{key_id}/stats` | user | Request / error counters |
| POST   | `/{key_id}/rotate` | user | Rotate (revokes old, issues new with same name+scopes) |
| DELETE | `/{key_id}` | user | Revoke a key |
| GET    | `/{key_id}/webhooks` | user | List webhooks attached to the key |
| POST   | `/{key_id}/webhooks` | user (paid) | Attach a webhook (SSRF-checked URL; secret returned once) |
| DELETE | `/{key_id}/webhooks/{webhook_id}` | user | Delete a webhook |

### ai_models (`/api/v1/ai-models`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `` | user | List active AI models (catalog) |

### approvals (`/api/v1/approvals`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET  | `` | user | List approval requests (default: pending) |
| GET  | `/count` | user | Pending approvals count |
| POST | `/{approval_id}/decide` | user | Approve or reject (publishes to engine via Redis) |

### files (`/api/v1/files`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `/{run_id}/{filename}` | user | Download a run attachment (local serve or S3 presigned redirect) |

### developer_docs (`/api/v1/developer`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `/openapi.json` | user | Filtered OpenAPI spec — public Developer API subset |

### webhooks (`/api/v1/agents` + `/api/v1/webhooks`)

Authenticated management (under `/agents`):

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET  | `/{agent_id}/webhooks` | user | Get webhook config (auto-creates row on first GET; paid tier) |
| PUT  | `/{agent_id}/webhooks` | user (paid) | Update callback URL / secret / events / active |
| POST | `/{agent_id}/webhooks/regenerate` | user | Rotate the trigger token |
| POST | `/{agent_id}/webhooks/test` | user | Send a synthetic delivery to the callback URL |
| GET  | `/{agent_id}/webhooks/deliveries` | user | List delivery attempts (cursor) |

Public trigger (token-gated):

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| POST | `/webhooks/{token}/trigger` | token | Start a run on behalf of the owner (credit + concurrency checks) |

---

## Admin API (`/api/v1/admin`)

All routes require `is_admin=true`. Most are read-only inspectors over the
same models the user API exposes, with broader visibility. Mutations are
limited to moderation (deactivate), credit adjustments, role/tier changes,
and AI-model catalog management.

### admin/analytics (`/admin/analytics`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `/overview` | admin | Platform-wide stats with day-over-day comparison |
| GET | `/growth` | admin | Daily growth series (signups, runs, revenue) |

### admin/users (`/admin/users`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET   | `` | admin | List users (filter, sort, paginate) |
| GET   | `/{user_id}` | admin | Full user detail |
| PATCH | `/{user_id}` | admin | Update tier, credits, status, admin flag |

### admin/agents (`/admin/agents`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET   | `` | admin | List agents across users |
| GET   | `/{agent_id}` | admin | Full agent detail |
| PATCH | `/{agent_id}` | admin | Moderate (deactivate, unpublish from marketplace) |

### admin/runs (`/admin/runs`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `` | admin | List runs across users |
| GET | `/{run_id}` | admin | Full run detail incl. steps |

### admin/orgs (`/admin/orgs`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET   | `` | admin | List organizations |
| GET   | `/{org_id}` | admin | Full org detail |
| PATCH | `/{org_id}` | admin | Update tier, credits, status |

### admin/billing (`/admin/billing`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET  | `/transactions` | admin | Credit transactions across the platform |
| POST | `/adjust-credits` | admin | Manually credit/debit a user or org (audited) |

### admin/audit_logs (`/admin/audit-logs`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `/user-events` | admin | User security events platform-wide |
| GET | `/admin-actions` | admin | All admin actions |

### admin/tools (`/admin/tools`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET   | `` | admin | List built-in tools |
| GET   | `/{tool_id}` | admin | Tool detail |
| PATCH | `/{tool_id}` | admin | Update metadata (description, schema, category, active) |
| POST  | `/{tool_id}/toggle` | admin | Enable/disable a tool |

### admin/ai_models (`/admin/ai-models`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET    | `` | admin | List AI models with admin filters |
| GET    | `/{model_id}` | admin | Model detail |
| POST   | `` | admin | Add a model to the catalog |
| PATCH  | `/{model_id}` | admin | Update model |
| POST   | `/{model_id}/toggle` | admin | Enable/disable |
| DELETE | `/{model_id}` | admin | Delete |
| POST   | `/lifecycle/health-check` | admin (rate-limited) | Run the daily provider health-check synchronously |
| POST   | `/lifecycle/catalog-poll` | admin (rate-limited) | Run the weekly catalog poll synchronously |
| GET    | `/lifecycle/events` | admin | Recent model lifecycle events |

### admin/workflows (`/admin/workflows`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET   | `` | admin | List workflows |
| GET   | `/{workflow_id}` | admin | Workflow detail |
| PATCH | `/{workflow_id}` | admin | Moderate (deactivate) |

### admin/knowledge_bases (`/admin/knowledge-bases`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET   | `` | admin | List knowledge bases |
| GET   | `/{kb_id}` | admin | KB detail |
| PATCH | `/{kb_id}` | admin | Moderate (deactivate) |

### admin/marketplace (`/admin/marketplace`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET    | `` | admin | List marketplace reviews |
| GET    | `/stats` | admin | Public-agent count, review count, average rating |
| GET    | `/{review_id}` | admin | Review detail |
| DELETE | `/{review_id}` | admin | Delete an inappropriate review |

### admin/custom_tools (`/admin/custom-tools`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET   | `` | admin | List custom tools (auth headers masked) |
| GET   | `/{tool_id}` | admin | Detail |
| PATCH | `/{tool_id}` | admin | Moderate (deactivate) |

### admin/mcp_servers (`/admin/mcp-servers`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `` | admin | List MCP servers |
| GET | `/{server_id}` | admin | Server detail |

### admin/schedules (`/admin/schedules`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `` | admin | List schedules |
| GET | `/{schedule_id}` | admin | Schedule detail |

### admin/webhooks (`/admin/webhooks`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `` | admin | List agent webhooks |
| GET | `/{webhook_id}` | admin | Webhook detail |

### admin/ab_tests (`/admin/ab-tests`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `` | admin | List A/B tests |
| GET | `/{test_id}` | admin | Test detail |

### admin/fine_tuning (`/admin/fine-tuning`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `` | admin | List fine-tune jobs |
| GET | `/{job_id}` | admin | Job detail |

### admin/alert_rules (`/admin/alert-rules`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `` | admin | List alert rules |
| GET | `/{rule_id}` | admin | Rule detail |

### admin/platform_keys (`/admin/platform-keys`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET   | `` | admin | List platform API keys |
| GET   | `/{key_id}` | admin | Key detail |
| PATCH | `/{key_id}/revoke` | admin | Revoke a key |

### admin/chat (`/admin/chat/sessions`)

| Method | Path | Auth | Purpose |
| ------ | ---- | ---- | ------- |
| GET | `` | admin | List chat sessions across all users |
| GET | `/{session_id}` | admin | Session detail with full message history |

---

## Further reading

- `docs/architecture/streaming.md` — WebSocket event payload shapes (`status_change`, `step`, `tool_call`, `thinking`, `approval`, `done`, ...), the Redis Pub/Sub channels (`run:<id>`, `sandbox:<id>`, `workflow_run:<id>`, `ab_test:<id>`, `approval:<run_id>:<id>`), and reconnect semantics.
- `docs/architecture/overview.md` — Engine, worker, and storage architecture.
- `docs/architecture/data-model.md` — Tables that back these endpoints.
- `docs/features/` — Per-feature deep dives:
  - `agents.md`, `runs.md`, `chat.md`, `workflows.md`, `widget.md`,
    `knowledge-bases.md`, `tools.md`, `billing.md`, `alerts.md`,
    `auth.md`, `organizations.md`, `model-lifecycle.md`.
- `docs/operations/` — Deployment, scaling, and on-call runbooks.
- `docs/PRICING.md` — Tier matrix, monthly credit allowances, plan-driven
  limits referenced by many endpoints.
