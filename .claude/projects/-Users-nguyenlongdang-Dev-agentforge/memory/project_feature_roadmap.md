---
name: Feature Roadmap
description: Prioritized list of upcoming features for AgentForge platform, tracked by implementation status
type: project
---

## Feature Roadmap (as of 2026-03-18)

### High Priority — Direct User Value

| # | Feature | Status | Notes |
|---|---------|--------|-------|
| 1 | **Agent Chat / Conversation Mode** | IN PROGRESS | Multi-turn conversations with agents. Transforms platform from task-runner to AI assistant. |
| 2 | **Knowledge Base / RAG Upload** | DONE | Upload docs (PDF, CSV, TXT), auto-chunk + embed into ChromaDB, semantic search during agent runs. Filters, concurrent recall. |
| 3 | **Custom Tool Builder** | DONE | User-defined HTTP-based tools with CRUD, test endpoint, SSRF protection, org sharing, and full frontend UI. |
| 4 | **Workflow Visual Builder (Drag & Drop)** | PLANNED | Canvas-based workflow editor with conditional branching (if/else). |

### Medium Priority — Enhanced Experience

| # | Feature | Status | Notes |
|---|---------|--------|-------|
| 5 | Agent Playground / Sandbox | DONE | Inline sandbox execution (no Celery), cheapest model forced, no credits, no DB persistence. Rate limit 3/hour, 60s timeout. System prompt/tools override, WebSocket streaming, Redis-only state. Playground tab on agent detail page. |
| 6 | Marketplace Reviews & Ratings | DONE | Rating/review system with star ratings, distribution summary, pagination, CRUD, and redesigned marketplace UI. |
| 7 | Webhook Testing UI | DONE | Inline test result panel with status code, duration, signature status, expandable request payload and response body. Test deliveries recorded in delivery log. |
| 8 | Run Comparison | DONE | Side-by-side comparison of 2-5 runs with metrics table, MDC markdown output, steps breakdown, best-performer highlighting. Compare mode on runs list, parallel fetching via useQueries. |
| 9 | Agent Import/Export | DONE | Export agent config as JSON; import for sharing/backup. Backend endpoints (GET export, POST import), frontend export button on detail page, import modal with file upload + preview on agents list. AgentExport inherits AgentCreate validation. |

### Lower Priority — Enterprise / Scale

| # | Feature | Status | Notes |
|---|---------|--------|-------|
| 10 | 2FA / TOTP | DONE | TOTP via pyotp, AES-256-GCM encrypted secrets, backup codes, UPinInput, atomic Redis session, OAuth enforcement. |
| 12 | Public API + API Docs | DONE | Platform API Keys (af_live_ prefix, SHA-256 hashed, scoped), dual auth (JWT + X-API-Key), rate limiting (60/min), developer settings page, API docs page with endpoint reference + code examples. |
| 13 | Workflow Conditional Branching | DONE | If/else logic based on step output. Discriminated union (agent/condition), 7 operators, pointer-based execution, MAX_EXECUTIONS guard, full frontend UI. |
| 14 | Usage Alerts & Budget Limits | DONE | Credit threshold alerts, monthly budget cap, cooldown to avoid spam, modern settings UI. |
| 15 | Activity Feed / Team Activity | DONE | Org activity feed with timeline UI, cursor pagination, filter tabs, record_activity instrumentation, dashboard widget. |
