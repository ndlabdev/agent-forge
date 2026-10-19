# AgentForge — Documentation

Reference docs for AgentForge, an AI agent builder platform. Code references
use `path:line` notation so you can jump to source directly.

> **Looking for ops docs?** Existing files live alongside this README:
> [DEPLOY.md](DEPLOY.md), [PRICING.md](PRICING.md),
> [PRODUCTION_AUDIT.md](PRODUCTION_AUDIT.md), [SCALING_PLAN.md](SCALING_PLAN.md).

## How the docs are organised

```
docs/
├── README.md                    ← you are here
├── architecture/                System-level: components, data model, streaming
├── features/                    Per-feature deep dives — what it does, how, why
├── api/                         Consolidated REST + WebSocket reference
├── flows/                       End-to-end user journeys with sequence diagrams
└── operations/                  Day-2 ops (runbook, monitoring, recovery)
```

## Where to start

| Audience | Read first |
|---|---|
| New engineer joining the team | [architecture/overview.md](architecture/overview.md) → [architecture/data-model.md](architecture/data-model.md) |
| Building a feature | feature doc → [api/reference.md](api/reference.md) |
| Debugging an incident | [operations/runbook.md](operations/runbook.md) → [architecture/streaming.md](architecture/streaming.md) |
| Deploying for the first time | [DEPLOY.md](DEPLOY.md) → [operations/runbook.md](operations/runbook.md) |
| External integration | [features/widget.md](features/widget.md) or [api/reference.md](api/reference.md) |

## Architecture

| Doc | Covers |
|---|---|
| [overview.md](architecture/overview.md) | Container topology, request lifecycle, sync vs async paths |
| [data-model.md](architecture/data-model.md) | 42 SQLAlchemy models grouped by domain, relationships |
| [streaming.md](architecture/streaming.md) | Worker → Redis pubsub → WebSocket event flow |

## Features

| Doc | Touches |
|---|---|
| [auth.md](features/auth.md) | Email/password, OAuth (Google/GitHub), JWT rotation, 2FA, refresh, sessions |
| [agents.md](features/agents.md) | CRUD, system prompts, model preference, tool binding, versions, templates, marketplace, import/export |
| [runs.md](features/runs.md) | One-shot execution, debug trace, re-run, ratings, attachments |
| [chat.md](features/chat.md) | Multi-turn sessions, message history, image upload, streaming |
| [tools.md](features/tools.md) | 17 built-in tools, custom HTTP tools, MCP servers, secret resolution |
| [knowledge-bases.md](features/knowledge-bases.md) | Document ingest (PDF/text/MD), chunking, embeddings, vector search |
| [batch-runs.md](features/batch-runs.md) | One agent over many tasks: the dispatcher, states, a batch from a table, export, security |
| [batch-runs-test-cases.md](features/batch-runs-test-cases.md) | Test cases and results for batch runs and the agent tool picker (2026-10-12, main account) |
| [multi-step-agents.md](features/multi-step-agents.md) | Agents with steps: agent / parallel / approval steps, "only run this step when…", references by step id, crash recovery, how their runs are stored |
| [evals.md](features/evals.md) | Eval Harness: suites and cases, how an eval runs (queue, dry-run tools), judging, results by agent version, automatic runs |
| [schedules.md](features/schedules.md) | Schedules: cron and time zones, the tick (late, skipped, overlap), pausing after failures or lost access, task variables, emailing results |
| [webhooks.md](features/webhooks.md) | Webhooks: the trigger URL (hashed token, any JSON via a template, Idempotency-Key, ?wait), callbacks (per person, sources, queue with retries, signing, pausing) |
| [evals-test-cases.md](features/evals-test-cases.md) | Test cases and results for the Eval Harness rebuild (2026-10-14) |
| [memory.md](features/memory.md) | Agent memory: the owner's notes, what the agent remembers about each signed-in person, who a run talks to, expiry, API |
| [memory-test-cases.md](features/memory-test-cases.md) | Test cases and results for memory (2026-10-13/14, main account) |
| [multi-step-steps-flow.md](features/multi-step-steps-flow.md) | How an agent with steps works now, end to end: building it, what each step does in a run, approval, cost, three worked examples, failures |
| [multi-step-steps-test-cases.md](features/multi-step-steps-test-cases.md) | Test cases and results for the simplified steps (2026-10-13, main account) |
| [multi-step-agents-flows.md](features/multi-step-agents-flows.md) | Review of P1–P6 (fixes, open points, LangGraph / LangSmith / LangChain assessment) and every flow case by case |
| [billing.md](features/billing.md) | Credit ledger, Stripe checkout & subscriptions, tier limits, BYOK |
| [widget.md](features/widget.md) | Embed widget: visitors' conversations (browser-held token), what a visitor's run may use, daily caps, framing and the cached look, markdown, language, sources, ratings |
| [widget-test-cases.md](features/widget-test-cases.md) | Test cases and results for the widget rebuild (2026-10-15/16, main account): automated, mutation and live in a browser |
| [organizations.md](features/organizations.md) | Organizations: roles, how far an agent is shared, shared resources by scope, approvals, whose runs, invitations, ownership, deleting, usage, API key scope |
| [organizations-test-cases.md](features/organizations-test-cases.md) | Test cases and results for the Organizations rebuild O0–O4 (2026-10-17/19): automated, mutation, dev data |
| [alerts.md](features/alerts.md) | Usage alerts, alert rules, alert events |
| [model-lifecycle.md](features/model-lifecycle.md) | Auto sync provider catalog, daily health check, weekly poll |

## API reference

| Doc | Covers |
|---|---|
| [reference.md](api/reference.md) | All ~180 endpoints across v1 + admin, grouped by router |

## User flows

End-to-end journeys with Mermaid sequence diagrams.

| Doc | Scenario |
|---|---|
| [01-user-signup.md](flows/01-user-signup.md) | Sign up via email and via Google OAuth |
| [02-create-agent.md](flows/02-create-agent.md) | Create agent → attach tools/KB → save version |
| [03-run-agent.md](flows/03-run-agent.md) | Start run → worker executes → WebSocket streams → complete |
| [04-chat-session.md](flows/04-chat-session.md) | Open chat → send message + image → assistant streams reply |
| [05-kb-ingest.md](flows/05-kb-ingest.md) | Upload PDF → chunk → embed → searchable in agent context |
| [06-billing-upgrade.md](flows/06-billing-upgrade.md) | Free → Pro upgrade via Stripe checkout |

## Operations

| Doc | Covers |
|---|---|
| [deploy-plan.md](operations/deploy-plan.md) | **Day-1 production deploy plan** — step-by-step from zero to live URL |
| [runbook.md](operations/runbook.md) | Day-2 ops: daily checks, common incidents, escalation, recovery |
| [DEPLOY.md](DEPLOY.md) | Original short deploy notes (kept for reference) |
| [PRODUCTION_AUDIT.md](PRODUCTION_AUDIT.md) | Sprint audit log (CRIT-DEPLOY-N references) |

## Conventions used in these docs

- **File links** use `path:line` format and resolve from repo root, e.g.
  [backend/app/core/engine.py:240](../backend/app/core/engine.py#L240).
- **Diagrams** are Mermaid — render natively on GitHub.
- **Code blocks** are copy-pasteable; environment-specific values are
  marked `<like-this>`.
- **Why-vs-what** — these docs explain *why* something is shaped this way,
  not just what it does (the code already shows what).
