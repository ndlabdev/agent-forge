---
name: project-overview
description: AgentForge project overview, tech stack, folder structure, and current progress. Use when asking about the project, what tech we use, what's been built, or what to work on next.
---

# AgentForge — AI Agent Platform

## What is this?
Nền tảng cho phép người dùng tạo, cấu hình và triển khai AI Agent tự động thực hiện tác vụ phức tạp (research, CSKH, xử lý dữ liệu, tự động hóa workflow).

## Tech Stack
- Backend: Python 3.12 + FastAPI
- Database: PostgreSQL 16 (async via asyncpg)
- Cache/Queue: Redis 7
- Vector DB: ChromaDB
- Task Queue: Celery
- LLM: Claude API (primary) + OpenAI GPT (fallback)
- Container: Docker + Docker Compose
- VPS: Hetzner (4vCPU, 8GB RAM)

## Project Structure
```
agentforge/
├── .env.example
├── .env
├── .gitignore
├── docker-compose.yml
└── backend/
    ├── Dockerfile
    ├── requirements.txt      # fastapi[standard], pydantic-settings
    ├── main.py               # Entry point
    └── app/
        ├── __init__.py       # App factory (create_app)
        ├── config.py         # Settings (Pydantic, no default for secrets)
        ├── api/              # API routes
        ├── core/             # Agent engine, LLM router, memory
        ├── models/           # SQLAlchemy models
        ├── schemas/          # Pydantic request/response
        ├── utils/            # Helpers
        ├── workers/          # Celery background tasks
        └── tools/            # Agent tools (search, email, ...)
```

## Current Progress

### Phase 1 — Done ✅
- [x] Project structure + folders
- [x] FastAPI setup + health endpoint
- [x] Config from .env (pydantic-settings, required secrets)
- [x] Docker + Docker Compose (dev override + prod)
- [x] Database models + Alembic migrations (users, agents, runs, credit_transactions, agent_memories)
- [x] Auth system (register / login / refresh token — JWT HS256)
- [x] Agent CRUD endpoints (cursor pagination)
- [x] Runs API (POST /agents/{id}/run, GET /runs, GET /runs/{id})
- [x] Celery worker (async task queue, lazy DB init after fork)
- [x] Agent Engine core loop (Plan → Execute → Observe → Repeat)
- [x] LLM Smart Router (Haiku vs Sonnet based on tier + task complexity)
- [x] Tools system (web_search, web_scrape, http_request + SSRF protection)
- [x] Memory system (ChromaDB recall + store, injected into system prompt)
- [x] Credit system (atomic deduction, audit trail via CreditTransaction)

### Phase 2 — Next
- [ ] Rate limiting (Redis, slowapi) on auth + run endpoints
- [ ] Concurrent runs limit per user
- [ ] Refresh token rotation + HttpOnly cookie
- [ ] email_send tool (Resend API)
- [ ] file_create tool (text/markdown/CSV)
- [ ] LLM response caching (Redis, TTL 1h)
- [ ] WebSocket streaming for run status
- [ ] Frontend
- [ ] Billing (Stripe)

## Target Users
1. Developers & tech-savvy users (giai đoạn đầu)
2. Marketers, content creators, freelancers
3. SME owners, startup founders

## Revenue Model
- Credit packs (giai đoạn đầu): $5/100 runs, $20/500 runs
- Subscription (growth): Free / $19 Pro / $49 Business per month
- BYOK: user mang API key riêng → LLM cost = $0 cho platform
