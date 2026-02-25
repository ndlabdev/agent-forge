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
- LLM: Claude API (primary), OpenAI GPT (fallback)
- Docker + Docker Compose
- VPS: Hetzner (4vCPU, 8GB RAM)

### Frontend
- Nuxt v4 (Vue 3 + Vite)
- TypeScript
- Tailwind CSS v4
- shadcn-vue (UI components)
- Pinia (state management)
- VueUse (composables)

## Project Structure
```
agentforge/
├── .env.example
├── .env
├── .gitignore
├── docker-compose.yml
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── main.py
│   └── app/
│       ├── __init__.py       # App factory (create_app) + CORS + security headers
│       ├── config.py         # Settings (Pydantic, no default for secrets)
│       ├── api/              # API route handlers
│       ├── core/             # Agent engine, LLM router, memory, Redis
│       ├── models/           # SQLAlchemy models (one file per table)
│       ├── schemas/          # Pydantic request/response schemas
│       ├── utils/            # security.py (JWT, bcrypt, hash_token)
│       ├── workers/          # Celery tasks (run_agent_task)
│       └── tools/            # Agent tools (web_search, web_scrape, ...)
└── frontend/
    ├── nuxt.config.ts
    ├── app.vue
    ├── pages/
    ├── components/
    ├── composables/
    ├── stores/               # Pinia stores
    └── types/
```

## Current Progress

### Phase 1 — Done ✅
- [x] Project structure + folders
- [x] FastAPI setup + health endpoint
- [x] Config from .env (pydantic-settings, required secrets have no defaults)
- [x] Docker + Docker Compose (dev override + prod)
- [x] Database models + Alembic migrations (users, agents, runs, credit_transactions, agent_memories)
- [x] Auth system (register / login / refresh token — JWT HS256)
- [x] Agent CRUD endpoints (cursor-based pagination)
- [x] Runs API (POST /agents/{id}/run, GET /runs, GET /runs/{id})
- [x] Celery worker (async task queue, lazy DB init after fork)
- [x] Agent Engine core loop (Plan → Execute → Observe → Repeat)
- [x] LLM Smart Router (Haiku vs Sonnet based on tier + task complexity)
- [x] Tools system (web_search, web_scrape, http_request + SSRF protection)
- [x] Memory system (ChromaDB recall + store, injected into system prompt)
- [x] Credit system (atomic deduction, audit trail via CreditTransaction)

### Phase 2 — Done ✅
- [x] Rate limiting (Redis, atomic Lua script) on auth + run endpoints
- [x] Concurrent runs limit per user (max 3 active)
- [x] Refresh token rotation + HttpOnly cookie + Redis SHA256 hash storage
- [x] email_send tool (Resend API)
- [x] file_create tool (text / markdown / CSV)
- [x] LLM response caching (Redis, TTL 1h, SHA256 cache key)
- [x] WebSocket streaming for run status (Redis Pub/Sub, 5 event types)
- [x] GET /users/me endpoint (profile + credits + tier)
- [x] Security headers middleware (X-Frame-Options, X-Content-Type-Options, etc.)
- [x] CORS configurable via ALLOWED_ORIGINS env var
- [x] Agent schema input validation (max_length on system_prompt 50k, description 5k)
- [x] WebSocket rate limiting (20 connections/min/user)
- [x] Redis auto-reconnect on connection failure

### Phase 3 — In Progress
- [ ] Frontend (Nuxt v4)
  - [ ] Auth pages (login, register)
  - [ ] Dashboard layout + sidebar
  - [ ] Agent list + create / edit / delete
  - [ ] Run creation + live status via WebSocket
  - [ ] Run history page
  - [ ] User profile + credit balance display
- [ ] Billing (Stripe)
  - [ ] Credit packs checkout
  - [ ] Stripe webhook handler
  - [ ] Credit top-up flow

## Target Users
1. Developers & tech-savvy users (early stage)
2. Marketers, content creators, freelancers
3. SME owners, startup founders

## Revenue Model
- Credit packs: $5 / 100 runs, $20 / 500 runs
- Subscription: Free / $19 Pro / $49 Business per month
- BYOK: users bring their own API key → $0 LLM cost for platform
