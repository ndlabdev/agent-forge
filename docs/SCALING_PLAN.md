# AgentForge — Scaling & Optimization Plan

> Audit date: 2026-03-24
> Target: Scale from 1 user to 1,000,000 concurrent users

---

## Current Architecture Snapshot

| Component        | Technology                          | Config (after Phase 2)                         |
| ---------------- | ----------------------------------- | ---------------------------------------------- |
| API              | FastAPI (async)                     | Horizontal-ready, GZip middleware              |
| Database         | PostgreSQL + async SQLAlchemy       | pool_size=20, PgBouncer optional, read replica |
| Cache            | Redis (dedicated `redis-cache`)     | allkeys-lru, 256MB                             |
| Broker           | Redis (dedicated `redis-broker`)    | noeviction, 512MB                              |
| PubSub           | Redis (dedicated `redis-pubsub`)    | noeviction, 128MB                              |
| Task Queue       | Celery (routed queues)              | 4 queues, dedicated broker Redis               |
| File Storage     | Local disk / S3 (pluggable)         | STORAGE_BACKEND=local\|s3, presigned URLs      |
| Frontend         | Nuxt 4 (CSR, ssr=false)            | CDN-ready via NUXT_PUBLIC_CDN_URL              |
| WebSocket        | FastAPI WS + dedicated Redis PubSub | 20 conn/user rate limit                        |
| Auth             | JWT (HS256) + Redis refresh tokens  | Access 15min, refresh 7 days                   |
| LLM Providers    | OpenAI, Anthropic, Google           | Circuit breaker, 90s timeout                   |

---

## Phase 1 — Code-Level Fixes (No infra changes)

> Goal: Fix performance bugs, optimize queries, add missing indexes
> Effort: 1-2 weeks
> Impact: Stable at **100-500 concurrent users**

### 1.1 Database — Query Optimization

#### 1.1.1 Admin Analytics: 13 separate COUNT queries -> 1 query

**File:** `backend/app/api/admin/analytics.py:33-94`

**Problem:** Overview endpoint fires 13 separate `SELECT COUNT(*)` queries sequentially.

**Fix:** Combine into single query with `CASE` expressions:
```python
# Before: 13 awaits
total_users = await db.scalar(select(func.count(User.id)))
total_agents = await db.scalar(select(func.count(Agent.id)))
# ... 11 more

# After: 1 query
result = await db.execute(select(
    func.count(distinct(User.id)).label("total_users"),
    func.count(distinct(Agent.id)).label("total_agents"),
    func.count(distinct(case((User.is_active.is_(True), User.id)))).label("active_users"),
    # ...
))
```

#### 1.1.2 Admin Users: Correlated subqueries -> JOIN with GROUP BY

**File:** `backend/app/api/admin/users.py:69-82`

**Problem:** `agent_count` and `run_count` are correlated scalar subqueries — executes 2 COUNT queries per row in result set.

**Fix:** Use lateral join or pre-aggregated subquery:
```python
# Before: correlated subquery (N+1)
agent_count_sq = select(func.count()).where(Agent.user_id == User.id).correlate(User).scalar_subquery()

# After: pre-aggregated subquery
agent_counts = (
    select(Agent.user_id, func.count(Agent.id).label("agent_count"))
    .group_by(Agent.user_id)
    .subquery()
)
# LEFT JOIN in main query
```

#### 1.1.3 Admin Orgs: Same correlated subquery pattern

**File:** `backend/app/api/admin/orgs.py:28-41`

**Problem:** Member count uses correlated subquery for every org row.

**Fix:** Same pattern as 1.1.2 — pre-aggregate with subquery + LEFT JOIN.

### 1.2 Database — Missing Indexes

#### 1.2.1 Full-text search indexes (GIN/trigram)

**Problem:** Multiple endpoints use `ILIKE '%keyword%'` on TEXT columns — forces sequential scan.

**Files & columns needing GIN trigram indexes:**

| File | Column | Used in |
| --- | --- | --- |
| `models/agent.py` | `Agent.name`, `Agent.description` | Marketplace search, admin |
| `models/run.py` | `Run.task` | Admin run search |
| `models/user.py` | `User.email` | Admin email search (all endpoints) |
| `models/knowledge_base.py` | `KnowledgeBase.name`, `KnowledgeBase.description` | Admin KB search |
| `models/custom_tool.py` | `CustomTool.name` | Admin tools search |

**Migration:**
```python
from sqlalchemy import text

# Enable trigram extension
op.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))

# Create GIN trigram indexes (CONCURRENTLY to avoid table locks)
op.create_index(
    "idx_agents_name_trgm", "agents", [text("name gin_trgm_ops")],
    postgresql_using="gin", postgresql_concurrently=True, if_not_exists=True,
)
op.create_index(
    "idx_agents_description_trgm", "agents", [text("description gin_trgm_ops")],
    postgresql_using="gin", postgresql_concurrently=True, if_not_exists=True,
)
# ... repeat for other columns
```

#### 1.2.2 Missing FK indexes

**PostgreSQL does NOT auto-index FK columns.** These FKs are missing indexes:

| Model | FK Column | Current state |
| --- | --- | --- |
| `agent.py` | `user_id` | Only partial index (is_active=true) |
| `run.py` | `schedule_id` | Only partial index (IS NOT NULL) |
| `run.py` | `workflow_run_id` | Only partial index (IS NOT NULL) |
| `notification.py` | `agent_id` | Only partial index (IS NOT NULL) |
| `notification.py` | `run_id` | Only partial index (IS NOT NULL) |
| `custom_tool.py` | `user_id` | Only partial index (is_active=true) |
| `custom_tool.py` | `org_id` | Only partial index (IS NOT NULL) |
| `org_invitation.py` | `invited_by` | No index at all |
| `credit_transaction.py` | `run_id` | Only partial index (IS NOT NULL) |
| `agent_memory.py` | `run_id` | Only partial index (IS NOT NULL) |

**Note:** Partial indexes are fine when queries ALWAYS include the WHERE condition. But admin endpoints query WITHOUT those conditions, causing full scans.

### 1.3 Database — Connection Pool

**File:** `backend/app/core/database.py`

**Change:**
```python
# Before
pool_size=10, max_overflow=20

# After
pool_size=20, max_overflow=40, pool_timeout=10
```

**Why:** Current 30 max connections bottleneck at 50+ concurrent requests. Reduce timeout from 30s to 10s — fail fast instead of hanging.

### 1.4 Backend — LLM Circuit Breaker

**Files:** `backend/app/core/providers/openai_adapter.py`, `anthropic_adapter.py`, `google_adapter.py`

**Problem:** No retry with backoff. No circuit breaker. Provider outage → all requests hang 90s → cascade failure.

**Fix:** Add circuit breaker pattern:
```python
# New file: backend/app/core/circuit_breaker.py
class CircuitBreaker:
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failing, reject immediately
    HALF_OPEN = "half_open"  # Testing recovery

    def __init__(self, failure_threshold=5, recovery_timeout=30):
        ...
```

- Track failures per provider
- After 5 consecutive failures → open circuit for 30s
- Return immediate error instead of waiting 90s timeout
- Exponential backoff with jitter on retries

### 1.5 Backend — Celery Task Routing

**File:** `backend/app/workers/celery_app.py`

**Problem:** All tasks share same worker pool. Email digest spike starves agent runs.

**Fix:** Define task queues:
```python
task_routes = {
    "app.workers.tasks.run_agent_task": {"queue": "agent_runs"},
    "app.workers.tasks.run_workflow_task": {"queue": "agent_runs"},
    "app.workers.tasks.send_*": {"queue": "notifications"},
    "app.workers.tasks.cleanup_*": {"queue": "maintenance"},
}
```

Run separate worker processes:
```bash
celery -A app.workers.celery_app worker -Q agent_runs -c 4
celery -A app.workers.celery_app worker -Q notifications -c 2
celery -A app.workers.celery_app worker -Q maintenance -c 1
```

### 1.6 Frontend — Missing Error Boundary

**Problem:** No `error.vue` catch-all page. Component crash → white screen.

**Fix:** Create `frontend/app/error.vue`:
```vue
<script setup lang="ts">
defineProps<{ error: { statusCode: number, message: string } }>()
const handleClear = () => clearError({ redirect: '/' })
</script>
```

### 1.7 Frontend — Fetch Timeout

**File:** `frontend/app/composables/useApi.ts`

**Problem:** No timeout on `$fetch` — requests can hang indefinitely.

**Fix:** Add `signal: AbortSignal.timeout(30_000)` to all fetch calls.

### 1.8 Frontend — WebSocket Buffer Limit

**Files:** `frontend/app/composables/useWebSocketBase.ts`

**Problem:** Events array grows unbounded. Long-running agent → memory leak.

**Fix:** Cap buffer at 1000 events, drop oldest.

### 1.9 Frontend — Auth Token Persistence

**File:** `frontend/app/composables/useApi.ts`

**Problem:** Token stored in `useState` (in-memory). Page reload → token lost → immediate `/auth/refresh` call. 1000 users reload = 1000 concurrent refresh requests.

**Fix:** Use `useCookie` with `httpOnly: false` for access token (or rely on existing refresh cookie + silent refresh on app init).

---

## Phase 2 — Infrastructure Scaling

> Goal: Horizontal scaling, high availability
> Effort: 2-4 weeks
> Impact: Stable at **1,000-10,000 concurrent users**

### 2.1 File Storage: Local Disk -> S3/R2

**Current:** Files saved to `/data/uploads/{user_id}/{run_id}/`

**Problem:** Single disk, no replication, blocks horizontal scaling (each API instance has different disk).

**Migration plan:**
1. Add S3 client (`aioboto3`) to `backend/app/utils/storage.py`
2. Upload flow: API receives file → stream directly to S3 (no local temp)
3. Download flow: Generate presigned URL (valid 1 hour) → redirect client
4. Background task: Migrate existing files from disk to S3
5. Config: `STORAGE_BACKEND=s3|local` for gradual rollout

**Files to modify:**
- `backend/app/utils/storage.py` — Add S3StorageBackend class
- `backend/app/api/v1/files.py` — Use presigned URLs for download
- `backend/app/config.py` — Add S3 config (bucket, region, credentials)
- `backend/app/api/v1/knowledge_bases.py` — KB document uploads

**Cost:** ~$4/month at 1K users, ~$46/month at 10K users (S3) or ~$7/month (R2)

### 2.2 Redis: Single Instance -> Separated Concerns

**Current:** 1 Redis instance handles everything.

**Split into 3:**

| Redis Instance | Purpose | Config |
| --- | --- | --- |
| `redis-cache` | Rate limiting, token storage, model cache | maxmemory-policy: allkeys-lru |
| `redis-broker` | Celery task broker + results | maxmemory-policy: noeviction |
| `redis-pubsub` | WebSocket pub/sub | maxmemory-policy: noeviction |

**Files to modify:**
- `backend/app/core/redis_client.py` — Multiple Redis client instances
- `backend/app/workers/celery_app.py` — Separate broker URL
- `backend/app/api/v1/runs.py` — Pub/sub uses dedicated connection

**Why:** Heavy Celery queue can evict rate-limit keys. Pub/sub memory spikes don't affect auth tokens.

### 2.3 Database: Add PgBouncer

**Problem:** Each API instance opens `pool_size` connections. 4 instances × 20 pool = 80 connections. PostgreSQL default `max_connections=100`.

**Fix:** PgBouncer in transaction pooling mode:
```ini
[pgbouncer]
pool_mode = transaction
default_pool_size = 100
max_client_conn = 1000
```

**Files to modify:**
- `backend/app/core/database.py` — Connect to PgBouncer instead of direct PG
- `docker-compose.yml` — Add PgBouncer service
- Disable SQLAlchemy pooling (`NullPool`) since PgBouncer handles it

### 2.4 Frontend: Add CDN

**Problem:** All static assets (JS, CSS, fonts, images) served from origin server.

**Fix:**
- Build frontend → upload to S3/R2
- CloudFront/Cloudflare CDN in front
- `nuxt.config.ts`: Set `app.cdnURL` for production

**Alternative (simpler):** Cloudflare proxy in front of entire app — automatic static caching + DDoS protection.

### 2.5 Database: Add Read Replicas

**Problem:** All queries hit primary. Admin analytics, list endpoints, marketplace search are read-heavy.

**Fix:**
- 1 read replica for heavy read queries
- Route admin endpoints + marketplace + list queries to replica
- `backend/app/core/database.py`: Add `get_read_db()` session factory

### 2.6 API: Horizontal Scaling

**Prerequisite:** S3 (2.1) + Redis separation (2.2) + PgBouncer (2.3)

**After those are done:**
- Run multiple API instances behind load balancer
- WebSocket: Sticky sessions (or external broker)
- Health check endpoint already exists (`/api/health`)

---

## Phase 3 — Production Hardening

> Goal: Reliability, observability, security improvements
> Effort: 2-3 weeks
> Impact: Production-ready for **10,000+ concurrent users**

### 3.1 Auth — Access Token Revocation ✅

**Problem:** Access tokens valid 15 min even after user banned/deleted. No server-side blacklist.

**Fix:** JTI added to all access tokens. Redis-based blacklist with per-token (`bl:{jti}`) and per-user (`bl_user:{user_id}`) revocation. Checked in `_authenticate_jwt()`.

**Files:** `backend/app/utils/security.py`, `backend/app/api/deps.py`, `backend/app/core/redis_client.py`

### 3.2 Auth — Refresh Token Rotation ✅

**Problem:** Same refresh token valid for 7 days. Stolen token = 7 days of access.

**Fix:** Already implemented — `issue_tokens()` creates new refresh token on every `/auth/refresh` call, overwriting old hash. Added: on reuse detection, all user tokens are now blacklisted (theft mitigation).

**File:** `backend/app/api/v1/auth.py`

### 3.3 Rate Limiting — Sliding Window ✅

**Problem:** Fixed-window rate limiting allows burst at window boundaries (double the limit).

**Fix:** Replaced INCR+EXPIRE with Redis sorted set sliding window via Lua script. Accurate Retry-After header calculated from oldest entry.

**File:** `backend/app/core/rate_limit.py`

### 3.4 Observability — Structured Logging ✅

**Problem:** Request logging to stdout. No correlation between log lines.

**Fix:**
- Correlation ID (`request_id`) via `contextvars.ContextVar` — injected into every log record
- `X-Request-ID` header propagated (or generated) per request
- JSON formatter includes `request_id` field in production
- Dev formatter shows `[request_id]` inline

**Files:** `backend/app/__init__.py`, `backend/app/core/logging_config.py`

### 3.5 Observability — Metrics ✅

**Prometheus metrics added:**
- `http_requests_total` counter (method, path, status)
- `http_request_duration_seconds` histogram (method, path)
- `ws_active_connections` gauge
- `task_duration_seconds` histogram (task_name)
- `llm_request_duration_seconds` histogram (provider, model)
- `llm_requests_total` counter (provider, model, status)
- Path normalization to avoid high-cardinality labels

**File:** `backend/app/core/metrics.py` with `/metrics` endpoint

### 3.6 Credit System — Reservation Pattern ✅

**Problem:** Credits deducted immediately. Failed tasks don't refund.

**Fix:**
1. Reserve credits before execution (type=`reservation`)
2. On success → confirm reservation (type=`deduction`)
3. On failure/timeout → release credits back, record as `refund`

**Files:** `backend/app/workers/tasks.py`

### 3.7 Request Body Size Limit ✅

**Problem:** No middleware limiting POST body size. Could accept 1GB payload → OOM.

**Fix:** `_BodySizeLimitMiddleware` rejects requests with `Content-Length > 10MB` before reading body. Returns 413 with structured error response.

**File:** `backend/app/__init__.py`

---

## Phase 4 — Scale to 100K+ Users

> Goal: Architecture redesign for massive scale
> Effort: 1-3 months
> Impact: Stable at **100,000-1,000,000 concurrent users**

### 4.1 WebSocket: Redis Pub/Sub -> Dedicated Message Broker

**Problem:** Each WebSocket client = 1 Redis pub/sub connection. 100K clients = 100K connections.

**Options:**
- **Kafka** — Best for high throughput, persistent messages
- **RabbitMQ** — Best for routing flexibility
- **NATS** — Lightest, best latency

**Architecture:**
```
Client <-> API (WS) <-> NATS/Kafka <-> Celery Worker
```

### 4.2 Celery -> Dedicated Task Engine

**Problem:** Celery with Redis broker doesn't scale past ~10K tasks/minute reliably.

**Options:**
- **SQS + Celery** — Drop-in broker replacement, auto-scales
- **Temporal** — Full workflow orchestration, retry, versioning
- **Hatchet** — Modern task queue built for AI workloads

### 4.3 Database Sharding

**Problem:** Single PostgreSQL (even with replicas) bottleneck at 1M+ rows in runs/notifications tables.

**Strategy:**
- Shard `runs` table by `user_id` (hash-based)
- Shard `notifications` by `user_id`
- Keep `users`, `agents`, `orgs` on primary (smaller tables)
- Use Citus or application-level sharding

### 4.4 API Gateway

**Add API Gateway (Kong/Envoy) for:**
- Global rate limiting (distributed)
- Request routing (API versions)
- Auth offloading (JWT validation at edge)
- Circuit breaking per upstream
- Request/response transformation

### 4.5 Microservice Extraction

**Split monolith into services if needed:**

| Service | Responsibility |
| --- | --- |
| `auth-service` | Login, register, token management |
| `agent-service` | Agent CRUD, configuration |
| `run-service` | Run execution, streaming, results |
| `billing-service` | Credits, subscriptions, transactions |
| `notification-service` | Email, in-app, webhooks |
| `admin-service` | Admin panel, analytics |

**Note:** Only split when team size or deployment frequency demands it. Monolith is fine until ~20 developers.

---

## Phase Summary

| Phase | Effort | Cost | Users supported | Key wins |
| --- | --- | --- | --- | --- |
| **Phase 1** | 1-2 weeks | $0 | 500 | Query optimization, indexes, circuit breaker, error handling |
| **Phase 2** | 2-4 weeks | ~$50-200/month | 10,000 | S3, Redis split, PgBouncer, CDN, horizontal scaling |
| **Phase 3** | 2-3 weeks | ~$50/month (logging) | 10,000+ | Auth hardening, observability, credit safety |
| **Phase 4** | 1-3 months | ~$500-2000/month | 1,000,000 | Message broker, task engine, sharding, API gateway |

---

## Checklist

### Phase 1 — Completed 2026-03-24
- [x] Combine admin analytics 13 queries into 3 (`admin/analytics.py`)
- [x] Fix admin users correlated subqueries → pre-aggregated LEFT JOIN (`admin/users.py`)
- [x] Fix admin orgs correlated subqueries → pre-aggregated LEFT JOIN (`admin/orgs.py`)
- [x] Add GIN trigram indexes for ILIKE searches — 7 indexes (`pg_trgm` enabled)
- [x] Add missing FK indexes — 10 indexes
- [x] Increase DB pool_size 10→20, max_overflow 20→40, timeout 30→10s (`core/database.py`)
- [x] Add LLM circuit breaker — per-provider + per-BYOK key (`core/circuit_breaker.py` + 3 adapters)
- [x] Add Celery task routing — 3 queues: agent_runs, notifications, maintenance (`workers/celery_app.py`)
- [x] Add frontend error.vue boundary — 404/403/500 pages (`app/error.vue`)
- [x] Add fetch timeout 30s via AbortSignal (`composables/useApi.ts`)
- [x] Add WebSocket buffer limit 1000 events (`composables/useWebSocket.ts`)
- [x] Fix auth token persistence — useState → useCookie (`composables/useApi.ts`)
- [x] Alembic migration `f4a8b1c9d3e7` — verified 17/17 indexes in DB

### Phase 2 — Completed 2026-03-24
- [x] Implement S3/R2 storage backend — abstract `StorageBackend` with local + S3 (`utils/storage.py`)
- [x] File download presigned URL redirect for S3 backend (`api/v1/files.py`)
- [x] Split Redis into 3 instances — cache (allkeys-lru), broker (noeviction), pubsub (noeviction) (`docker-compose.yml`)
- [x] Separate Redis clients — `get_redis()` (cache), `get_pubsub_redis()` (WS pub/sub), Celery uses `REDIS_BROKER_URL` (`core/redis_client.py`, `workers/celery_app.py`)
- [x] WebSocket pub/sub uses dedicated `get_pubsub_redis()` (`api/v1/runs.py`, `api/v1/workflows.py`)
- [x] Add PgBouncer — transaction pooling mode, `NullPool` when enabled (`core/database.py`, `docker-compose.yml`)
- [x] Add CDN config for frontend — `NUXT_PUBLIC_CDN_URL` + `$production` override (`nuxt.config.ts`)
- [x] Add read replica — `get_read_db()` session factory, `DATABASE_READ_URL` config (`core/database.py`)
- [x] Route admin analytics, users list, orgs list, marketplace to read replica
- [x] Docker Compose updated — PgBouncer service, 3 Redis instances, Celery worker with all queues
- [x] Config: `STORAGE_BACKEND`, `S3_*`, `REDIS_BROKER_URL`, `REDIS_PUBSUB_URL`, `DATABASE_READ_URL`, `PGBOUNCER_ENABLED`
- [x] `.env.example` updated with all new config vars
- [x] `requirements.txt` — added `aioboto3==14.1.0`

### Phase 3 — Completed 2026-03-24
- [x] Access token revocation — JTI blacklist + user-level revocation via Redis (`utils/security.py`, `api/deps.py`, `core/redis_client.py`)
- [x] Refresh token rotation — reuse detection blacklists all user tokens (`api/v1/auth.py`)
- [x] Sliding window rate limiting — Redis sorted set Lua script, atomic retry-after (`core/rate_limit.py`)
- [x] Structured logging — correlation IDs via `ContextVar`, JSON formatter, `X-Request-ID` header (`core/logging_config.py`, `__init__.py`)
- [x] Prometheus metrics — HTTP latency/counter, WS gauge, LLM/task histograms, `/metrics` endpoint (`core/metrics.py`)
- [x] Credit reservation pattern — reserve→confirm/refund with idempotency guard (`workers/tasks.py`)
- [x] Request body size limit — 10MB middleware with safe Content-Length parsing (`__init__.py`)
- [x] `requirements.txt` — added `prometheus_client==0.22.1`

### Phase 4
- [ ] Replace Redis Pub/Sub with NATS/Kafka
- [ ] Replace Celery Redis broker with SQS/RabbitMQ
- [ ] Implement database sharding strategy
- [ ] Add API Gateway
- [ ] Evaluate microservice extraction (if team grows)
