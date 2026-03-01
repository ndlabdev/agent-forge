---
name: project-overview
description: AgentForge project overview, tech stack, folder structure, and current progress. Use when asking about the project, what tech we use, what's been built, or what to work on next.
---

# AgentForge — AI Agent Platform

## What is this?
A platform that lets users create, configure, and deploy AI Agents to autonomously handle complex tasks (research, customer support, data processing, workflow automation).

## Tech Stack

### Backend
- Python 3.12 + FastAPI
- PostgreSQL 16 (async via asyncpg)
- Redis 7 (cache + pub/sub + rate limiting)
- ChromaDB (vector DB for agent memory)
- Celery (task queue)
- LLM: Claude API (Haiku 4.5, Sonnet 4.6, Opus 4.6)
- Stripe (payments)
- Docker + Docker Compose
- VPS: Hetzner (4vCPU, 8GB RAM)

### Frontend
- Nuxt 4 (Vue 3 + Vite, SSR disabled — SPA mode)
- TypeScript
- Nuxt UI v4 (Tailwind CSS v4)
- TanStack Query via @peterbud/nuxt-query
- Valibot (validation)
- VueUse (composables)

## Project Structure
```
agentforge/
├── Makefile
├── docker-compose.yml
├── docker-compose.override.yml    # Dev overrides
├── docker-compose.prod.yml        # Production config
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── main.py
│   └── app/
│       ├── __init__.py       # App factory + CORS + security headers
│       ├── config.py         # Settings (Pydantic, no default for secrets)
│       ├── api/              # API route handlers
│       │   ├── deps.py       # get_current_user dependency
│       │   ├── health.py     # Health check
│       │   └── v1/           # auth, users, agents, runs, billing
│       ├── core/             # Agent engine, LLM router, memory, Redis
│       ├── models/           # SQLAlchemy models (one file per table)
│       ├── schemas/          # Pydantic request/response schemas
│       ├── utils/            # security.py (JWT, bcrypt, hash_token)
│       ├── workers/          # Celery tasks (run_agent_task)
│       └── tools/            # Agent tools (web_search, web_scrape, ...)
└── frontend/
    ├── nuxt.config.ts
    ├── app.vue
    ├── app/
    │   ├── pages/            # File-based routing
    │   ├── components/       # Auto-imported by folder/name
    │   ├── composables/      # useApi, useWebSocket
    │   ├── queries/          # TanStack Query definitions
    │   ├── types/            # TypeScript interfaces
    │   ├── utils/            # formatters, constants
    │   ├── validations/      # Valibot schemas
    │   ├── layouts/          # default (sidebar), auth (centered)
    │   └── middleware/        # auth guard
    └── public/
```

## Current Progress

### Phase 1 — Done ✅
- [x] Project structure + folders
- [x] FastAPI setup + health endpoint
- [x] Config from .env (pydantic-settings, required secrets have no defaults)
- [x] Docker + Docker Compose (dev override + prod)
- [x] Database models + Alembic migrations (users, agents, runs, credit_transactions, agent_memories)
- [x] Auth system (register / login / refresh token / logout — JWT HS256)
- [x] Agent CRUD endpoints (cursor-based pagination)
- [x] Runs API (POST /agents/{id}/run, GET /runs, GET /runs/{id})
- [x] Celery worker (async task queue, lazy DB init after fork)
- [x] Agent Engine core loop (Plan → Execute → Observe → Repeat)
- [x] LLM Smart Router (Haiku vs Sonnet vs Opus based on tier + task complexity)
- [x] Tools system (web_search, web_scrape, http_request + SSRF protection)
- [x] Memory system (ChromaDB recall + store, injected into system prompt)
- [x] Credit system (atomic deduction, audit trail via CreditTransaction)

### Phase 2 — Done ✅
- [x] Rate limiting (Redis, atomic Lua script) on auth + run endpoints
- [x] Concurrent runs limit per tier (free: 3, pro: 10, business: 100)
- [x] Refresh token rotation + HttpOnly cookie + Redis SHA256 hash storage
- [x] email_send tool (Resend API)
- [x] file_create tool (text / markdown / CSV)
- [x] LLM response caching (Redis, TTL 1h, SHA256 cache key)
- [x] WebSocket streaming for run status (Redis Pub/Sub, 5 event types)
- [x] GET /users/me endpoint (profile + credits + tier)
- [x] Security headers middleware
- [x] CORS configurable via ALLOWED_ORIGINS env var
- [x] Agent schema input validation
- [x] WebSocket rate limiting (20 connections/min/user)
- [x] Redis auto-reconnect on connection failure

### Phase 3 — Done ✅
- [x] Frontend (Nuxt 4)
  - [x] Auth pages (login, register)
  - [x] Dashboard layout + sidebar with credit balance
  - [x] Agent list + create / edit / delete with filters
  - [x] Run creation modal + live status via WebSocket
  - [x] Run history page with advanced filters
  - [x] Run detail page with steps timeline
  - [x] User profile settings page
  - [x] Billing page (credit balance, plans, model pricing)
  - [x] Responsive design + dark mode support
- [x] Model-based credit pricing (Haiku: 1, Sonnet: 3, Opus: 15 credits/run)
- [x] Tier-based concurrent limits
- [x] Billing (Stripe)
  - [x] Credit packs checkout (100/$5, 500/$22, 1500/$55)
  - [x] Stripe webhook handler (idempotent credit top-up)
  - [x] Transaction history (paginated, color-coded)
  - [x] Credit top-up flow (checkout → Stripe → webhook → credits added)

## Revenue Model
- **Credit packs**: $5/100, $22/500, $55/1500 (margin: 54-62%)
- **Subscription plans**:
  - Free: $0, 100 credits to start, Haiku only, 3 concurrent runs
  - Pro: $24/mo, 600 credits/month, Haiku + Sonnet, 10 concurrent runs
  - Business: $59/mo, 1800 credits/month, all models incl. Opus, unlimited runs
- **Credit cost per model**: Haiku 1, Sonnet 3, Opus 15 credits/run (matches API cost ratio)

## Target Users
1. Developers & tech-savvy users (early stage)
2. Marketers, content creators, freelancers
3. SME owners, startup founders
