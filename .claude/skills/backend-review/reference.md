# Backend Reference

## Tech Stack
- Python 3.12 + FastAPI 0.133
- SQLAlchemy 2.0 (async via asyncpg) — modern `select()` / `Mapped[]` syntax
- PostgreSQL 16 — JSONB, partial indexes, composite indexes
- Redis 7 (async via redis.asyncio) — cache, pub/sub, rate limiting, token storage
- Celery 5.6 — task queue with Redis broker
- Pydantic v2 — request/response validation
- ChromaDB — vector DB for agent memory
- LLM: Anthropic Claude, OpenAI, Google Gemini

## Project Structure
```
backend/app/
├── __init__.py          # App factory, middleware, exception handlers
├── config.py            # Pydantic BaseSettings (no defaults for secrets)
├── api/
│   ├── deps.py          # Auth: get_current_user, get_owned_agent, require_admin, get_active_org
│   ├── health.py        # GET /api/health (unauthenticated)
│   ├── v1/              # All versioned endpoints (one file per domain)
│   └── admin/           # Admin-only endpoints
├── core/
│   ├── database.py      # AsyncSession factory: pool_size=10, max_overflow=20, pool_pre_ping=True
│   ├── engine.py        # Agent loop: MAX_STEPS=15, MAX_TOOL_CALLS=20, TIMEOUT=120s
│   ├── llm_router.py    # Model selection, cost estimation, tier limits
│   ├── rate_limit.py    # Redis Lua-script atomic rate limiter
│   ├── redis_client.py  # Singleton Redis, SHA256-hashed token storage
│   └── providers/       # LLM adapters + errors.py (sanitize_error)
├── models/              # SQLAlchemy ORM (one file per table, 36 models)
├── schemas/             # Pydantic schemas (30 files)
├── tools/               # base.py (30s timeout, 10KB limit), registry.py, 17+ tools
├── utils/               # security.py (JWT/bcrypt), storage.py, pagination.py, crypto.py
├── services/            # Business logic
└── workers/             # celery_app.py + tasks.py
```

## Naming Conventions
| Element | Convention | Example |
|---------|-----------|---------|
| Files | snake_case | `credit_transaction.py` |
| Classes | PascalCase | `CreditTransaction` |
| Functions | snake_case | `get_current_user()` |
| Constants | UPPER_SNAKE | `MAX_STEPS = 15` |
| API routes | kebab-case URLs | `/api/v1/knowledge-bases` |
| Model IDs | UUID v4 client-generated | `default=lambda: str(uuid4())` |
| Timestamps | TIMESTAMP WITH TIMEZONE | `server_default=func.now()` |
| Error codes | UPPER_SNAKE | `INVALID_TOKEN`, `RATE_LIMIT_EXCEEDED` |

## Authentication Architecture
- **Access Token**: JWT HS256, 15 min expiry, in `Authorization: Bearer` header
- **Refresh Token**: 7 days, rotated after every use, SHA256 hash in Redis
- **Password**: bcrypt 12 rounds via `bcrypt` library directly (NOT passlib)
- **2FA**: TOTP via `pyotp`, backup codes, 5-min session tokens
- **API Keys**: X-API-Key header, hashed comparison, scoped access
- **Token storage**: Redis with TTL — HMAC constant-time comparison

## Database Connection Pool
```python
create_async_engine(
    settings.DATABASE_URL,
    pool_size=10, max_overflow=20,  # 30 max connections
    pool_pre_ping=True,             # Health check before reuse
    pool_recycle=1800,              # Recycle after 30 min
    pool_timeout=30,
)
AsyncSessionFactory = async_sessionmaker(engine, expire_on_commit=False)
```

## Rate Limit Configuration
| Endpoint | Limit | Window | Key |
|----------|-------|--------|-----|
| register | 3 | 1 hour | IP |
| login | 5 | 15 min | IP |
| run | 10 | 60 sec | user_id |
| sandbox | 3 | 1 hour | user_id |
| kb_upload | 20 | 1 hour | user_id |
| api_key_create | 20 | 1 hour | user_id |
| org_create | 5 | 1 hour | user_id |
| webhook_test | 10 | 1 hour | user_id |
| checkout | 5 | 60 sec | user_id |
| API key ops | 60 | 60 sec | per key |

## Celery Configuration
- `task_acks_late=True` — re-queue on crash
- `worker_prefetch_multiplier=1` — one task at a time
- `task_soft_time_limit=600`, `task_time_limit=660`
- Beat: schedules=60s, digests=3600s, cleanup=3600s
- Distributed locks via `SET NX EX` for beat tasks

## Tool System
- Abstract base: `Tool` with `_run()` method
- Execution: 30s timeout, 10KB output limit, errors always wrapped in `ToolResult`
- Registry: 17 built-in factories + custom tools from DB
- Sensitive keys redacted via `_sanitize_tool_input()`
- SSRF protection in `_ssrf.py` for HTTP/web tools

## Security Headers (middleware in __init__.py)
- `X-Frame-Options: DENY`
- `X-Content-Type-Options: nosniff`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Permissions-Policy: camera=(), microphone=(), geolocation=()`
- `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`
- Production: `Strict-Transport-Security: max-age=31536000; includeSubDomains`

## Docker Services
- `backend` — FastAPI app (non-root appuser)
- `worker` — Celery worker (shares uploads_data volume)
- `beat` — Celery Beat scheduler (own container)
- `postgres` — PostgreSQL 16 Alpine
- `redis` — Redis 7 Alpine (no persistence, requirepass in prod)
- `chromadb` — ChromaDB latest (v2 API)

## Response Format
```python
# Success
{"status": "success", "data": {...}}
{"status": "success", "data": [...], "meta": {"next_cursor": "...", "total": 42}}

# Error
{"code": "ERROR_CODE", "message": "Human readable"}
```

## Concurrent Run Limits
| Tier | Max Concurrent |
|------|---------------|
| free | 3 |
| pro | 10 |
| business | 100 |

## Credit Costs
| Model | Credits/Run |
|-------|------------|
| Haiku | 1 |
| Sonnet | 3 |
| Opus | 15 |
