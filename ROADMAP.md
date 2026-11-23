# AgentForge — Feature Roadmap

> Last updated: 2026-03-19

## Completed Features

- [x] Agent CRUD, versioning, export/import, cloning, templates
- [x] Agent execution with WebSocket streaming & sandbox
- [x] Multi-step agents (agent, parallel, condition and approval steps)
- [x] Cron-based agent scheduling (timezone-aware)
- [x] Knowledge base with document upload & RAG retrieval
- [x] Built-in tools (17+): web search, code execute, email, HTTP, scrape, etc.
- [x] Custom Tools — user-defined HTTP API tools with test UI
- [x] MCP Server Integration — connect to external MCP-compatible tool servers
- [x] Stripe billing, credits, subscriptions (personal + org)
- [x] Analytics dashboard — cost, tokens, errors, model comparison
- [x] Marketplace — browse, clone, review/rate public agents
- [x] Organizations — teams, invites, activity feed, agent assignments
- [x] Auth — email/password, OAuth (Google/GitHub), 2FA/TOTP, backup codes
- [x] Admin panel — users, agents, orgs, billing, tools, models, runs, audit logs
- [x] Platform API Keys with scopes + developer docs page
- [x] Webhooks with signed callbacks
- [x] BYOK (Bring Your Own Key) for LLM providers
- [x] Notifications — in-app + email digests
- [x] Run management — export (MD/JSON), compare, file attachments

---

## Planned Features

### Priority 1 — High Impact

#### 1.1 Conversation Mode (Multi-turn Chat)

- **Status:** Not started
- **Why:** Currently agents only support single task → result. Users can't have ongoing dialogues.
- **Scope:**
  - [ ] DB: `conversations` table (session_id, agent_id, user_id, title, created_at)
  - [ ] DB: `conversation_messages` table (role, content, tool_calls, tokens, cost)
  - [ ] API: `POST /conversations` — create session for an agent
  - [ ] API: `POST /conversations/:id/messages` — send message, get streamed response
  - [ ] API: `GET /conversations` — list sessions with last message preview
  - [ ] API: `GET /conversations/:id` — get full message history
  - [ ] API: `DELETE /conversations/:id` — delete session
  - [ ] Engine: context window management (summarize/compress when too long)
  - [ ] Engine: tool use within conversation turns
  - [ ] Frontend: chat UI with message bubbles + streaming
  - [ ] Frontend: conversation list sidebar
  - [ ] Frontend: inline tool call display within chat
  - [ ] Frontend: start new conversation from agent detail page
  - [ ] WebSocket: real-time message streaming in chat mode

#### 1.2 Agent-to-Agent Collaboration

- **Status:** Done (L1–L2; design in `docs/AGENT_COLLABORATION_DESIGN.md`)
- **Why:** Complex tasks often need multiple specialists (researcher + writer + reviewer).
- **Scope:**
  - [x] DB: run tree (`parent_run_id`, `root_run_id`, `depth`) + partial indexes; `agents.collaboration_config`
  - [x] Engine: hidden `delegate_to_agent` tool — coordinator calls other agents as tools (dynamic roster)
  - [x] Engine: sequential pattern + safety caps (depth ≤2, ≤3 child runs, $10 + 570s budget)
  - [x] API: `GET /runs/{id}/tree`; `is_tree_node` flag on run detail
  - [x] Frontend: delegation tree visualization (live) + collaboration config UI on agent detail
  - [x] Reliability: orphan-child reaper (beat task) refunds credits + closes stuck child runs
  - [x] Engine: shared context between agents — notes per delegation tree, versioned (`read_shared_state` / `write_shared_state`) — docs/features/multi-agent.md
  - [x] Engine: parallel fan-out / fan-in — delegate calls of one turn run side by side, in the root's task (asyncio, no separate orchestrator: the children wait on I/O); limits enforced under a lock per tree, deadlines propagated (2026-11-23)
  - [ ] Engine: debate pattern — deferred
  - [ ] Org-shared sub-agents — deferred (L1 is personal-only)

---

### Priority 2 — Nice to Have

#### 2.1 Prompt A/B Testing

- **Status:** Removed 2026-10 — see `docs/AB_TEST_PLAN.md`
- **Why:** Users can't objectively compare which system prompt or model works best.
- **Scope:**
  - [x] DB: `ab_tests`, `ab_test_variants`, `ab_test_runs` tables with indexes
  - [x] DB: Alembic migration for all A/B testing tables
  - [x] API: CRUD + start + cancel + results + runs endpoints
  - [x] Engine: Celery task for sequential execution with auto-scoring (cost, tokens, latency, output length, success rate)
  - [x] Frontend: A/B test creation wizard (variants with prompt/model override, task list)
  - [x] Frontend: side-by-side variant comparison cards with best-by-metric badges
  - [x] Frontend: task × variant results matrix table

#### 2.2 Multi-modal Input

- **Status:** Done
- **Why:** Modern LLMs support vision/audio but agents only accept text + file attachments.
- **Scope:**
  - [x] Engine: image input support (base64) for vision-capable models
  - [x] Engine: audio transcription preprocessing (Whisper) → text, provider-agnostic
  - [x] Engine: model capability detection (`supports_vision` routing + fail-closed fallback)
  - [x] Engine: chat-history image replay (model remembers images across turns)
  - [x] Security: image magic-byte verification (anti-spoof); audio tier gating (paid only)
  - [x] Frontend: image + audio drag-drop in run/chat input (tier-aware limits)
  - [ ] Frontend: audio recording (upload only — in-browser recording not built)
  - [~] Frontend: multi-modal preview in run history (image thumbnail in picker; past-message images shown as icon — thumbnail TODO)

#### 2.3 Agent Monitoring & Alerts

- **Status:** Done
- **Why:** Users have no proactive notification when agents degrade (high fail rate, cost spikes).
- **Scope:**
  - [x] DB: `alert_rules` + `alert_events` tables with FK indexes
  - [x] Celery beat: periodic alert evaluation task (2-min interval, Redis distributed lock)
  - [x] Alert channels: in-app notification, email
  - [ ] Anomaly detection: compare against rolling averages
  - [x] Frontend: alert rules CRUD with validation (UForm + Valibot)
  - [x] Frontend: alert history with deferred loading
  - [x] Frontend: stats dashboard (active rules, total rules, 24h events)

---

### Priority 3 — Future Ideas

| Feature | Description |
|---|---|
| **Marketplace Monetization** | Agent creators charge credits for usage. Revenue sharing model. |
| **Plugin System** | Community-built plugins for new tools, UI widgets, integrations. |
| **Agent Fine-tuning** | Collect successful runs as training data. Fine-tune models on best outputs. |
| **Mobile App** | Native app for monitoring agents, viewing runs, triggering quick tasks. |
| **Embeddable Chat Widget** | Drop-in widget for websites — connect to an AgentForge agent. |
