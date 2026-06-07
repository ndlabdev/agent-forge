# AgentForge — Feature Roadmap

> Created: 2026-04-07
> Last updated: 2026-04-07

---

## Current Feature Inventory

| # | Domain | Status | Key Capabilities |
|---|--------|--------|-----------------|
| 1 | Authentication | Done | Email, Google/GitHub OAuth, 2FA (TOTP + backup), token revocation |
| 2 | User Management | Done | Profile, quotas, session revocation, account deletion |
| 3 | Agents | Done | CRUD, versioning, templates, import/export, memory, notification settings |
| 4 | Execution | Done | WebSocket streaming, sandbox/playground, cancel, rating |
| 5 | Scheduling | Done | Cron schedules, interval-based, enable/disable |
| 6 | Workflows | Done | Multi-agent sequential orchestration, live streaming |
| 7 | Tools | Done | 24 built-in tools, custom HTTP tools, MCP server integration |
| 8 | Webhooks | Done | Trigger URL, callback, batch trigger, delivery tracking |
| 9 | Knowledge Bases | Done | Document upload (PDF/TXT/CSV/DOCX), ChromaDB vector search, RAG |
| 10 | Billing | Done | Stripe checkout, subscriptions, credit packs, credit reservation |
| 11 | Organizations | Done | Create/join, invitations, member management, agent assignments |
| 12 | Analytics | Done | Runs/cost/error trends, model comparison, scheduled vs manual |
| 13 | Alerts | Done | Custom alert rules (performance/error/cost), usage alerts |
| 14 | Audit Logs | Done | User events, admin actions, org activity feed |
| 15 | Marketplace | Done | Public agents, clone, reviews/ratings |
| 16 | A/B Testing | Done | Variant comparison, statistical results |
| 17 | Fine-tuning | Done | Datasets from rated runs, job management |
| 18 | Admin Panel | Done | 20+ pages, full CRUD, detail modals for all resources |
| 19 | Developer Portal | Done | Platform API keys, OpenAPI docs, code examples |
| 20 | Scaling (Phase 1-3) | Done | Query optimization, S3, Redis split, PgBouncer, read replica, CDN, metrics |

---

## New Features Roadmap

### Phase A — Core Experience (Target: Sprint 1-2)

#### A1. Agent Chat Mode (Multi-turn Conversation)
> Priority: **HIGH** | Effort: 2 weeks

Currently agents run single tasks only. Chat mode enables interactive multi-turn conversations.

**Backend:**
- [x] `ChatSession` model — `id, agent_id, user_id, title, rollups (message_count/total_tokens/total_cost), last_message_at, created_at, updated_at`
- [x] `ChatMessage` model — `id, session_id, sequence, role (user/assistant/system), content, run_id?, attachments?, tokens, cost, error?, created_at`
- [x] Alembic migration `c1h2a3t4m5s6` — both tables + indexes (session/seq, agent, user/recency)
- [x] `POST /agents/{agent_id}/chat/sessions` — create new chat session
- [x] `GET /agents/{agent_id}/chat/sessions` — list sessions (cursor pagination)
- [x] `GET /chat/sessions/{session_id}` — get session with message history
- [x] `PATCH /chat/sessions/{session_id}` — rename
- [x] `DELETE /chat/sessions/{session_id}` — cascade delete messages
- [x] `POST /chat/sessions/{session_id}/messages` — send message (auto-title first message, creates Run, links assistant placeholder, triggers Celery `run_chat_message_task`)
- [x] `GET /chat/sessions/{session_id}/messages` — cursor pagination (before_sequence)
- [x] `WebSocket /chat/sessions/{session_id}/ws/{run_id}` — proxies existing `run:{id}` Redis channel
- [x] `AgentEngine.run()` accepts optional `history` param; `truncate_chat_history()` compresses old turns by char limit + drops oldest until under token budget
- [x] Celery `run_chat_message_task` — builds history from DB, calls engine, finalizes ChatMessage + session rollups inside same transaction as Run update
- [x] Run rate limit (existing dependency) protects send-message endpoint
- [x] RBAC: 4 new scopes `chat:create/read/update/delete` added to `VALID_SCOPES`

**Frontend:**
- [x] Chat tab in `/agents/[id]` (between Run and Playground)
- [x] `chat/ChatPanel.vue` — 2-column layout (SessionList + ChatArea)
- [x] `chat/SessionList.vue` — list with search, new button, rename/delete via dropdown
- [x] `chat/SessionItem.vue` — row with title, msg count, relative time
- [x] `chat/ChatArea.vue` — header + MessageList + InputBar, attaches WS on assistant placeholder
- [x] `chat/MessageList.vue` — auto-scroll on new message / streaming text
- [x] `chat/MessageBubble.vue` — user/assistant bubble with error + "view run" link
- [x] `chat/StreamingMessage.vue` — animated cursor during stream
- [x] `chat/InputBar.vue` — auto-resize textarea, Enter to send, Shift+Enter newline
- [x] Composable `useChatWebSocket()` (reuses `useStreamWebSocket` from useWebSocket)
- [x] Query hooks `useChat.ts` — sessions list (infinite), session detail, create/update/delete, send-message, messages pagination
- [x] Query keys registered in `keys.ts`
- [x] Types `chat.ts`

**Admin:**
- [x] `GET /admin/chat/sessions` — list with search/filter + total
- [x] `GET /admin/chat/sessions/{id}` — detail with messages
- [x] `/admin/chat-sessions` Vue page — table + detail modal + sidebar nav link

---

#### A2. Secret / Environment Variables
> Priority: **HIGH** | Effort: 1 week

Secure secret storage for agent tool configurations.

**Backend:**
- [x] `Secret` model — `id, user_id, org_id, name, encrypted_value, description, is_active, timestamps`
- [x] Encryption via existing AES-256-GCM (`encrypt_api_key` from `utils/crypto.py`)
- [x] `GET /secrets` — list secrets (values never returned)
- [x] `POST /secrets` — create secret (with rate limiting 30/hr)
- [x] `PATCH /secrets/{secret_id}` — update secret value/description
- [x] `DELETE /secrets/{secret_id}` — delete secret
- [x] `PATCH /secrets/{secret_id}/toggle` — enable/disable secret
- [x] Org-level secrets visible to all org members
- [x] Partial unique indexes for name uniqueness (handles NULL org_id)
- [x] Alembic migration `s1e2c3r4e5t6`
- [ ] Template resolution: replace `{{SECRET_NAME}}` in tool configs before execution

**Frontend:**
- [x] `/settings/secrets` page with security overview, how-it-works guide
- [x] `secret/Card.vue` — secret card with status, dates, actions
- [x] `secret/AddForm.vue` — create form with valibot validation
- [x] `secret/EditModal.vue` — update modal with valibot validation
- [x] `secret/ConfirmModal.vue` — reuses `CommonConfirmModal`
- [x] Query hooks `useSecrets.ts` (list, create, update, toggle, delete)
- [x] Types `secret.ts`, validation `validations/secret.ts`, query keys
- [x] Settings navigation link added
- [x] Secret picker in custom tool form (headers, body fields) with `SecretPicker.vue` modal
- [x] Backend: `_resolve_secrets()` in custom_tool_executor.py — decrypts `{{SECRET_NAME}}` at runtime

---

### Phase B — Power Features (Target: Sprint 3-4)

#### B1. Embeddable Agent Widget
> Priority: **HIGH** | Effort: 2 weeks

Allow users to embed agents as chat widgets on external websites.

**Backend:**
- [x] `AgentWidget` model — `id, agent_id, user_id, widget_key, config (JSONB), allowed_domains (JSONB), stats`
- [x] `GET /agents/{agent_id}/widget` — get widget config
- [x] `POST /agents/{agent_id}/widget` — create/update widget config
- [x] `PATCH /agents/{agent_id}/widget` — partial update (domains, config, is_active)
- [x] `DELETE /agents/{agent_id}/widget` — remove widget
- [x] `POST /agents/{agent_id}/widget/regenerate-key` — regenerate widget key
- [x] `GET /widget/{widget_key}/config` — public config endpoint
- [x] `POST /widget/{widget_key}/chat` — public chat (Pydantic schema, rate limited 10/min/IP)
- [x] `WebSocket /widget/{widget_key}/ws/{run_id}` — public streaming (widget_key auth, no JWT)
- [x] Domain validation (Origin header vs allowed_domains, per-item hostname pattern validation)
- [x] Per-widget IP rate limiting, BYOK/credit/concurrent checks, advisory lock
- [x] Security headers: `frame-ancestors *` for embed pages, CORS for widget API, `Vary: Origin`
- [x] Alembic migration `w1d2g3t4e5m6`

**Frontend:**
- [x] Widget tab in agent detail page (Pro+ tier gate)
- [x] `widget/ConfigForm.vue` — color picker, position, messages, domain allowlist
- [x] `widget/EmbedCode.vue` — script tag embed code with copy button
- [x] `widget/Stats.vue` — conversation count, status, toggle/regenerate/delete actions
- [x] `WidgetTab.vue` — orchestrates create/update/delete with CommonConfirmModal
- [x] Query hooks `useWidgets.ts` (query, create, update, delete, regenerate)
- [x] Types `widget.ts`, query keys

**Widget SDK:**
- [x] `widget-embed.js` — standalone script, injects iframe + toggle button, responsive, fetches config color
- [x] `widget-embed.html` — full chat UI: header, messages, typing dots, input, error handling, disable on auth errors
- [x] Responsive: 440px/360px breakpoints, equal margins on mobile
- [x] `<script src="..."></script>` one-liner embed

---

#### B2. Batch Run / Bulk Execution
> Priority: **MEDIUM** | Effort: 1.5 weeks

Run an agent with multiple inputs simultaneously.

**Backend:**
- [x] `BatchRun` model — `id, agent_id, user_id, status, total/completed/failed/cancelled counts, concurrency`
- [x] `BatchRunItem` model — `id, batch_id, run_id, position, task, status, error`
- [x] `POST /agents/{agent_id}/batch-runs` — create batch (rate limited 5/min, credit pre-check)
- [x] `POST /agents/{agent_id}/batch-runs/estimate` — estimate credits before starting
- [x] `GET /batch-runs` — list batch runs (filter by agent_id)
- [x] `GET /batch-runs/{batch_id}` — batch detail with items + run results (JOIN)
- [x] `POST /batch-runs/{batch_id}/cancel` — cancel pending items (atomic UPDATE + rowcount)
- [x] `GET /batch-runs/{batch_id}/export` — export results as JSON
- [x] Celery task in `workers/tasks.py`: sequential processing, SQL-level atomic counters, cancellation check every 10 items
- [x] Credit estimation before execution
- [x] Pydantic validation: max 500 tasks, 1-10000 chars each, concurrency 1-20, post-strip empty check
- [x] Alembic migration `b1a2t3c4h5r6` with FK index on run_id

**Frontend:**
- [x] Batch tab in agent detail (Pro+ tier gate)
- [x] `batch/InputForm.vue` — textarea + CSV/TXT/JSON file upload (2MB limit), valibot validation, debounced parsing
- [x] `batch/ResultsTable.vue` — UTable with progress bar, cancel/export buttons
- [x] `batch/HistoryList.vue` — previous batches list
- [x] Auto-refresh detail every 3s while running
- [x] Export as JSON download
- [x] Status colors in `constants.ts` (typed `BadgeColor`)

---

#### B3. Human-in-the-Loop (Approval Workflow)
> Priority: **MEDIUM** | Effort: 2 weeks

Agent pauses at sensitive steps and waits for human approval.

**Backend:**
- [x] `approval_config` JSONB field on Agent model — enabled, tools list, timeout_seconds
- [x] `ApprovalRequest` model — run_id, agent_id, tool_name, tool_input (sanitized), status, decided_by/at, timeout
- [x] Engine pauses before tool execution: creates ApprovalRequest + Notification, waits via Redis pub/sub
- [x] `GET /approvals` — list requests (Literal status filter: pending/approved/rejected/expired/all)
- [x] `GET /approvals/count` — count pending
- [x] `POST /approvals/{id}/decide` — approve/reject, publishes decision via Redis
- [x] WebSocket event `approval_needed` with approval_id, tool, input
- [x] In-app notification created automatically when approval needed
- [x] Auto-expire timeout via `asyncio.timeout`, separate DB session for safety
- [x] `POST /runs/{run_id}/rerun` — re-run failed/timeout runs with attachments

**Frontend:**
- [x] Inline approval card in `LiveStream.vue` — Approve/Reject directly in run detail
- [x] `Timeline.vue` shows `approval_needed` event (orange dot)
- [x] `ApprovalConfig.vue` in agent Configuration tab — enable, select tools, set timeout (valibot validated)
- [x] Re-run button on failed/timeout run detail pages
- [x] Typed `ApprovalConfigUpdate` schema in AgentUpdate/AgentOut (not raw dict)

---

### Phase C — Enterprise Features (Target: Sprint 5-6)

#### C1. RBAC (Role-Based Access Control)
> Priority: **MEDIUM** | Effort: 2 weeks

Granular permissions beyond owner/member.

**Backend:**
- [x] `permissions.py` — 11 permissions, 4 roles (Owner/Admin/Editor/Viewer), role→permission mapping, hierarchy
- [x] `require_org_permission(permission)` dependency factory in deps.py
- [x] `GET /orgs/roles` — list roles with permissions
- [x] `PATCH /orgs/members/{user_id}/role` — change role (owner-only, hierarchy enforced)
- [x] `RoleAssign` schema with `Literal["admin", "editor", "viewer"]`
- [x] `can_manage_role()` hierarchy check — higher roles can manage lower
- [x] Activity logging for role changes

**Frontend:**
- [x] Role dropdown in MemberList (owner sees dropdown for non-owners, others see badge)
- [x] Color-coded role badges (owner=primary, admin=info, editor=success, viewer=neutral)
- [x] `useChangeRoleMutation` + `useRolesQuery` hooks
- [x] Role types + constants (`OrgRole`, `ROLE_LABELS`, `ASSIGNABLE_ROLES`)
- [x] Org settings page wired with `@change-role` handler

---

#### C2. SSO / SAML (Enterprise Auth)
> Priority: **MEDIUM** | Effort: 2 weeks

Enterprise single sign-on.

**Backend:**
- [ ] `SSOConfig` model — `id, org_id, provider (saml/oidc), metadata_url, entity_id, certificate, enabled`
- [ ] SAML 2.0 SP implementation (python3-saml)
- [ ] OIDC provider support (generic, Okta, Azure AD)
- [ ] `GET /orgs/sso` — get SSO config
- [ ] `PUT /orgs/sso` — configure SSO
- [ ] `GET /auth/sso/{org_slug}` — initiate SSO login
- [ ] `POST /auth/sso/callback` — handle SSO callback
- [ ] Auto-provision users on first SSO login
- [ ] Enforce SSO-only login for org members (optional)
- [ ] IP allowlisting per org

**Frontend:**
- [ ] SSO configuration page in org settings
- [ ] SSO login button on login page (org slug based)
- [ ] IP allowlist management UI

---

#### C3. Agent Observability / Debug Mode
> Priority: **MEDIUM** | Effort: 1.5 weeks

Deep execution tracing for debugging.

**Backend:**
- [x] `debug_mode` boolean on Run model + migration
- [x] `debug: true` flag on RunCreate schema → passed through API → worker → engine
- [x] Engine captures per-step debug data: system prompt, messages count, last user message, raw LLM response
- [x] Tool calls in debug mode: full unsanitized input + full result (no truncation)
- [x] `GET /runs/{run_id}/trace` — returns full trace with debug data (403 if not debug run)
- [x] Debug data stored inline in steps JSONB (no separate model needed)

**Frontend:**
- [x] Debug toggle (🐛 switch) next to Run button in RunTab
- [x] `DebugTrace` type in run.ts
- [x] StepsTimeline: orange "Debug Trace" section showing system prompt, message count, last user message, raw response
- [x] Expandable per-step with full token/latency/cost metrics

---

### Phase D — Nice-to-Have (Backlog)

#### D1. Export & Reporting
> Priority: **LOW** | Effort: 1 week | Status: **Done (L1–L2)**

- [x] Export analytics as CSV (`/analytics/export`: summary / cost_by_agent / runs; formula-injection safe)
- [x] Scheduled email reports (weekly/monthly summary via `send_reports` beat task + opt-in)
- [x] Cost allocation report per agent (CSV + in the email report)
- [ ] PDF export — deferred to L3 (needs a PDF writer dependency)
- [ ] Per-org-member allocation, custom dashboard builder — deferred

#### D2. Prompt Library
> Priority: **LOW** | Effort: 1 week | Status: **Done**

**Backend:**
- [x] `PromptTemplate` + `PromptTemplateVersion` models (header + immutable versions, 3NF)
- [x] Alembic migrations `p1l2t3m4p5l6` (tables + 9 indexes incl. partial unique on (user,name) WHERE org_id IS NULL, GIN on tags WHERE is_public)
- [x] Alembic migration `p2l3a4g5e6n7` — agents.prompt_template_id + prompt_version_pinned + prompt_template_values
- [x] Render service (`services/prompt_render.py`) — regex-only `{{var}}` substitution, no Jinja → no SSTI risk; single-pass, no recursive expansion; SECRET_ prefix reserved
- [x] Resolver service (`services/prompt_resolver.py`) — 2-layer Redis cache (current_version 5min, content 24h immutable)
- [x] Engine integration in `core/engine.py` — resolves template + renders before wrapping with memory/KB context; graceful fallback on resolve error
- [x] Worker fire-and-forget `_bump_prompt_template_use()` on successful runs
- [x] CRUD + versioning endpoints with `SELECT ... FOR UPDATE` to serialize version bumps; UNIQUE (template_id, content_hash) for dedupe with 409 DUPLICATE_CONTENT
- [x] Render preview, publish/unpublish, marketplace list/clone, secret-reference block on publish
- [x] RBAC permissions (prompts.create/edit/delete/publish), 4 roles, platform-key scopes (prompts:read/write)
- [x] Rate limits: create 20/hr, version 30/hr, publish 10/hr, render 60/hr, clone 10/min
- [x] Audit log on delete/publish/unpublish

**Frontend:**
- [x] `/prompt-library` index page with search, inline create form
- [x] `/prompt-library/[id]` detail page — metadata edit, version creation, version list, preview, publish/delete
- [x] `/marketplace/prompts` browse + clone
- [x] Components: Card, Editor (variable auto-detect), VariableEditor, VersionList, PreviewModal, PublishModal, PickerModal
- [x] Agent edit tab `AgentPromptLink` — pick/unlink template, set per-agent variable values, optional version pinning
- [x] Types, Valibot validations, TanStack Query hooks
- [x] Sidebar nav link

**Tests:**
- [x] 20 unit tests for prompt_render covering SSTI safety, recursive-expansion prevention, required-var enforcement, value length cap, secret detection, hash determinism

#### D3. Multi-modal Input
> Priority: **LOW** | Effort: 1 week | Status: **Done**

- [x] Image upload in run/chat input (tier-aware limits, drag-drop)
- [x] Vision model routing (Claude / Gemini / OpenAI via `supports_vision`, fail-closed)
- [x] File attachment processing in agent context (text/PDF inline + image blocks)
- [x] Audio input via transcription (Whisper → text, paid tiers, 25MB)
- [x] Chat-history image replay (≤2 recent image turns, ≤3 images, token-bounded)
- [x] Hardening: image magic-byte anti-spoof, image-aware token estimation
- Follow-ups: image >10MB on paid tiers (F-A1), audio magic-byte (F-A2), transcription/image credit metering (F-A4)

#### D4. Advanced Workflow Builder
> Priority: **LOW** | Effort: 3 weeks | Status: **Partial (L1–L2)** — see `docs/ADVANCED_WORKFLOW_DESIGN.md`

- [x] Parallel execution branches (step_type=parallel, asyncio.gather, ≤5 branches, identity-map-safe)
- [x] Conditional routing (if/else) — already existed
- [x] Loop nodes — via conditional back-jumps (bounded by MAX_EXECUTIONS=50)
- [x] Agent-to-agent message passing — covered by Agent-to-Agent Collaboration (#2)
- [ ] Visual drag-and-drop editor — deferred to L3 (needs graph lib + linear→DAG data-model redesign)

---

## Progress Tracker

| Feature | Phase | Priority | Status | Target | Notes |
|---------|-------|----------|--------|--------|-------|
| A1. Chat Mode | A | HIGH | **Done** | Sprint 1 | Multi-turn chat, WS streaming, 9 components, admin page, RBAC, history truncation |
| A2. Secrets | A | HIGH | **Done** | Sprint 1 | CRUD + toggle + valibot + migration + template resolution + secret picker |
| B1. Embed Widget | B | HIGH | **Done** | Sprint 2 | Full CRUD, public chat + WS, embed.js SDK, responsive UI |
| B2. Batch Run | B | MEDIUM | **Done** | Sprint 3 | Full CRUD, Celery task, UTable, file upload, export JSON |
| B3. Human-in-the-Loop | B | MEDIUM | **Done** | Sprint 3 | Approval workflow + inline UI + re-run + Redis pub/sub |
| C1. RBAC | C | MEDIUM | **Done** | Sprint 4 | 4 roles, 11 permissions, hierarchy, role dropdown in member list |
| C2. SSO/SAML | C | MEDIUM | Not started | Sprint 5 | Enterprise requirement |
| C3. Debug Mode | C | MEDIUM | **Done** | Sprint 5 | Debug toggle, per-step trace, system prompt + raw response viewer |
| D1. Export | D | LOW | **Done** | Backlog | CSV export (3 reports, injection-safe) + scheduled weekly/monthly email reports; PDF deferred |
| D2. Prompt Library | D | LOW | **Done** | Backlog | Templates + versions, render service, marketplace, agent link tab |
| D3. Multi-modal | D | LOW | **Done** | Backlog | Image + audio (Whisper), vision routing, chat image replay, magic-byte hardening |
| D4. Advanced Workflows | D | LOW | **Partial** | Backlog | Parallel steps + loop (back-jump) done; visual DAG editor deferred |

---

## Architecture Notes

- All new features should follow existing patterns: FastAPI router + SQLAlchemy model + Pydantic schema + TanStack Query + Valibot validation
- WebSocket features use existing `useWebSocketBase.ts` composable
- New models require Alembic migrations
- Admin endpoints should include detail modals following existing pattern
- Credit costs for new features (chat, batch) must integrate with reservation pattern from Phase 3
