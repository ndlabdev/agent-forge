---
name: backend-review
description: Review backend Python/FastAPI code for security, performance, database optimization, and best practices. Use when writing or modifying backend code, asked to review/audit/optimize backend, or before deploying.
---

# AgentForge — Backend Code Review

## How to execute
1. Run `git diff` (or `git diff HEAD` if staged) to identify changed files
2. If no changes, review files the user mentioned or most recently modified backend files
3. Launch **6 review agents in parallel** (one per section below), passing the full diff/file list
4. Fix each issue directly — do not just report
5. If a fix changes DB schema, create an Alembic migration and remind user: `docker compose down && docker compose up -d`
6. After fixes, run `cd backend && python -m py_compile app/<file>.py` on each changed file

For full backend reference details, see [reference.md](reference.md).

## Review Sections (run in parallel)

### 1. Security Hardening
- Every protected endpoint has `Depends(get_current_user)` — exceptions: health, login, register, OAuth callback, marketplace browse
- Admin endpoints use `Depends(require_admin)` — never inline `if user.is_admin`
- Org endpoints verify membership via `get_active_org()` or `require_org_owner()`
- `get_owned_agent()` checks personal ownership AND org assignment
- WebSocket auth validates JWT from query param, checks `type == "access"` and `user.is_active`
- All path params for file paths use `resolve().is_relative_to()`
- File uploads: MIME type + extension validated server-side
- All strings have Pydantic `max_length` matching DB columns
- Webhook URLs validated with `check_ssrf()` before HTTP request
- No user input in f-string log messages — use `%s` formatting
- No hardcoded secrets — all from `get_settings()` with no fallback defaults
- Error messages sanitized via `sanitize_error()` — no stack traces to users
- BYOK keys encrypted with AES-256-GCM, never logged or in responses
- Validation error handler strips `input` and `ctx` fields (can echo submitted values)

### 2. Database & Indexing
- Every `WHERE` column has an index (single or composite)
- Every `ORDER BY` column part of an index
- PostgreSQL does NOT auto-index FK columns — add explicit indexes
- Partial indexes for booleans: `postgresql_where="is_active = true"`
- No N+1 queries — use `joinedload()`, `selectinload()`, or JOIN
- `select(func.count())` for counting — NEVER `len(result.all())`
- Cursor-based pagination: `WHERE created_at < :cursor ORDER BY created_at DESC LIMIT :n`
- No `SELECT *` in list endpoints — select specific columns for hot paths
- Batch operations: `update().where()` — not loop-and-commit
- All list endpoints have `.limit()` cap (100-200)
- New columns: `nullable=True` or `server_default` — avoid table locks on ALTER
- Index creation: `if_not_exists=True`, `postgresql_concurrently=True` for large tables
- Credit deduction: atomic `UPDATE ... WHERE credits >= cost RETURNING credits`
- Use `server_default=func.now()` for timestamps — not Python `datetime.now()`

### 3. API Design & Validation
- All POST/PUT/PATCH validated with Pydantic schemas — not raw `dict`
- String fields: `min_length` + `max_length` matching DB constraints
- Numeric fields: `ge`/`le` constraints
- Enum fields: `Literal[...]` against known values
- Array fields: `max_length` on list + validation per item
- All endpoints return `{"status": "success", "data": ...}` wrapper
- Error format: `{"code": "ERROR_CODE", "message": "Human readable"}`
- HTTP codes: 200 (get/update), 201 (create), 204 (delete), 400/401/403/404/422/429
- No 500 for expected failures
- `password_hash`, `encrypted_key`, `callback_secret` excluded from responses
- DB errors never surface raw SQL
- LLM errors stripped of API keys

### 4. Rate Limiting
- Auth endpoints (login, register, forgot-password): strict per-IP limits
- Run creation: per-user limit
- WebSocket connections: per-user limit
- File uploads, API key creation, org creation: per-user limits
- Rate limit keys include `user_id` — not just IP
- Implementation: atomic Lua script `INCR + EXPIRE` in Redis

### 5. Performance & Async
- No blocking I/O in async: no `open()`, `time.sleep()`, sync HTTP
- CPU-bound (PDF, BeautifulSoup, regex): `loop.run_in_executor()` or `asyncio.to_thread()`
- No `signal.SIGALRM` — use `asyncio.wait_for()` (safe in threads/workers)
- DB sessions: `async with` context manager — never leaked
- Redis: `redis.asyncio` client, singleton via `get_redis()`
- Celery: `asyncio.run()` at top level, session factory cached per event loop
- Independent operations: `asyncio.gather()` — not sequential awaits
- Agent execution in Celery worker — API returns 201 immediately
- Beat tasks use distributed locks (`SET NX EX`)

### 6. Code Quality
- No mutable default args: `def func(items=None)` not `def func(items=[])`
- No bare `except:` — catch specific exceptions
- No silent `except: pass` — at minimum log
- All functions have type hints for params and return
- `str | None = None` not `Optional[str]`
- No `print()` — use `logger`
- No unused imports, variables, commented-out code
- Structured logging: `logger.info/warning/error` with context (run_id, agent_id, user_id)

## Output Format

```
## Security
- [CRITICAL] Description → Fix applied
- [HIGH] Description → Fix applied

## Database
- [INDEX] Missing index → Fix applied
- [QUERY] N+1 / inefficient → Fix applied

## API Design
- [VALIDATION] Missing constraint → Fix applied
- [LEAK] Data leakage → Fix applied

## Performance
- [BLOCKING] Blocking in async → Fix applied
- [PERF] Optimization applied

## Code Quality
- [BUG] Logic error → Fix applied
- [CLEANUP] Dead code removed
```

Priority: CRITICAL security → Data leaks → Blocking async → Database → API validation → Performance → Cleanup
