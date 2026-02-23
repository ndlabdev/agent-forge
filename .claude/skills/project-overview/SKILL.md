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
- [x] Project structure + folders
- [x] FastAPI setup + health endpoint
- [x] Config from .env (pydantic-settings, no default for secrets)
- [ ] Docker + Docker Compose
- [ ] Database models + Alembic migration
- [ ] Auth system (register/login/JWT)
- [ ] Agent Engine core
- [ ] Tools system
- [ ] Frontend
- [ ] Billing

## Target Users
1. Developers & tech-savvy users (giai đoạn đầu)
2. Marketers, content creators, freelancers
3. SME owners, startup founders

## Revenue Model
- Credit packs (giai đoạn đầu): $5/100 runs, $20/500 runs
- Subscription (growth): Free / $19 Pro / $49 Business per month
- BYOK: user mang API key riêng → LLM cost = $0 cho platform
