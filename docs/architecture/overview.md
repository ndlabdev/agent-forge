# AgentForge — Architecture Overview

> Audience: a senior engineer joining the team. Goal: full mental model in 15 minutes.

AgentForge is a multi-tenant platform that lets users build, configure, and run autonomous LLM agents. A request to "run an agent" is a long-lived (seconds to minutes) workload that calls third-party LLM APIs, executes tools (HTTP, code, vector search, MCP servers, etc.), persists results, and streams progress back to a browser. The system is therefore split between a **synchronous HTTP API** (admin/CRUD) and an **asynchronous execution pipeline** (agent runs, scheduled jobs, notifications).

Everything ships as Docker containers orchestrated by `docker-compose.yml` (dev) and `docker-compose.yml` + `docker-compose.prod.yml` (prod overlay).

---

## 1. System diagram

```mermaid
flowchart LR
    subgraph Edge
        U[Browser / API client]
        CADDY[caddy<br/>:80, :443<br/>TLS + reverse proxy]
    end

    subgraph App["Application tier"]
        FE[frontend<br/>Nuxt 4 SSR<br/>:3000]
        BE[backend<br/>FastAPI + uvicorn<br/>:8000]
        WK[worker<br/>Celery prefork<br/>queues: agent_runs,<br/>notifications, maintenance, default]
        BEAT[beat<br/>Celery beat scheduler]
    end

    subgraph Data["Stateful tier"]
        PGB[pgbouncer<br/>:5432<br/>transaction pool, 100/1000]
        PG[(postgres:18 + pgvector<br/>:5432<br/>app data + RAG vectors / full-text)]
        RC[(redis-cache<br/>:6379 / host :6379<br/>allkeys-lru, ephemeral)]
        RB[(redis-broker<br/>:6379 / host :6380<br/>AOF everysec, durable)]
        RP[(redis-pubsub<br/>:6379 / host :6381<br/>ephemeral, fan-out)]
    end

    subgraph Backup["Backup sidecars"]
        PBK[postgres-backup<br/>pg_dump -> volume + S3]
    end

    U -->|HTTPS / WSS| CADDY
    CADDY -->|/api, /docs, WS| BE
    CADDY -->|/ static + SSR| FE

    FE -->|server-side fetch /api/v1| BE

    BE -->|asyncpg| PGB
    PGB --> PG
    BE -->|cache, response cache,<br/>rate limit counters| RC
    BE -->|enqueue task| RB
    BE -->|SUBSCRIBE run:{id}| RP

    WK -->|fetch task| RB
    WK -->|asyncpg via NullPool| PGB
    WK -->|PUBLISH run:{id}| RP

    BEAT -->|beat_schedule ticks| RB


    PG --> PBK
```

Ports listed `container / host` only differ in dev (`docker-compose.override.yml`); in prod only Caddy is exposed (`docker-compose.prod.yml:21-29`). Containers reach each other by service name on the default Compose bridge network.

---

## 2. Tech stack

| Layer | Tech | Version | Purpose |
|---|---|---|---|
| Reverse proxy | Caddy | `caddy:2-alpine` | TLS termination, Let's Encrypt, HSTS, gzip/zstd, WS proxy |
| Frontend runtime | Nuxt | `^4.3.1` | SSR + SPA hydration, file-routed UI |
| UI kit | Nuxt UI | `^4.4.0` | Component library on top of Tailwind v4 |
| Data fetching | `@peterbud/nuxt-query` | `^1.5.2` | TanStack Query wrapper, cache + invalidation |
| Validation (FE) | Valibot | `^1.0.0` | Form + payload schemas |
| Markdown | `@nuxtjs/mdc`, Shiki | `0.20.2`, `^4.0.2` | Rendered chat messages with code highlighting |
| Charts | `nuxt-charts` | `^2.1.3` | Analytics dashboards |
| Package manager (FE) | Bun | `1.2.0` | `bun install`, `bun run dev` |
| Backend framework | FastAPI | `0.142.2` | HTTP + WebSocket + OpenAPI |
| ASGI server | uvicorn | `0.54.0` | `--reload` in dev |
| ORM / DB driver | SQLAlchemy 2 async + asyncpg | `2.1.2` / `0.31.0` | Async Postgres |
| Migrations | Alembic | `1.20.0` | Auto-applied on backend start (worker disables via `AUTO_MIGRATE=0`) |
| Task queue | Celery | `5.6.3` | Prefork worker, 4 queues, beat scheduler |
| Cache + broker + pubsub | redis-py | `7.2.0` | One client lib, three physical Redis instances |
| Auth | python-jose + bcrypt + pyotp | `3.5.0` / `5.0.0` / `2.10.0` | JWT, password hashing, TOTP 2FA |
| LLM SDKs | anthropic, openai, google-genai | `1.11.0`, `3.23.0`, `2.27.0` | Provider adapters in `backend/app/core/providers/` (anthropic/openai run on httpx2) |
| Vector search | pgvector (python) | `0.5.0` | SQLAlchemy `Vector` type; HNSW cosine indexes |
| Embeddings | gemini-embedding-2 (default) | 1536 dims | `backend/app/core/embeddings.py`; provider/model configurable |
| Payments | stripe | `14.4.0` | Subscriptions + credit purchases |
| Object storage | aioboto3 | `14.1.0` | S3-compatible uploads, backups |
| Observability | prometheus_client, Sentry SDK | `0.26.0` | `/metrics`, error tracking |
| Database | PostgreSQL + pgvector | `pgvector/pgvector:pg18` | Everything, including RAG vectors (HNSW) and full-text (`unaccent` + GIN) |
| Connection pooler | PgBouncer | `edoburu/pgbouncer:1.22.1-p0` | Transaction pool, 100 default / 1000 client conn |

---

## 3. Request lifecycle — sync path

A typical browser interaction (e.g. `GET /api/v1/agents`) flows like this:

```mermaid
sequenceDiagram
    actor U as Browser
    participant CD as Caddy
    participant FE as Nuxt SSR
    participant BE as FastAPI
    participant PGB as PgBouncer
    participant PG as Postgres
    participant RC as redis-cache

    U->>CD: HTTPS GET /agents
    CD->>FE: proxy /
    FE->>BE: SSR fetch /api/v1/agents (Cookie + JWT)
    BE->>BE: _RequestLoggingMiddleware<br/>(X-Request-ID, metrics)
    BE->>BE: _BodySizeLimitMiddleware (<=10MB)
    BE->>BE: _SecurityHeadersMiddleware<br/>(CSP, XFO, HSTS)
    BE->>BE: CORSMiddleware<br/>(ALLOWED_ORIGINS)
    BE->>BE: deps.get_current_user<br/>(JWT decode, user lookup)
    BE->>RC: rate-limit counter INCR<br/>(check_rate_limit)
    BE->>PGB: SELECT ... FROM agents
    PGB->>PG: forward (transaction pool)
    PG-->>PGB: rows
    PGB-->>BE: rows
    BE-->>FE: 200 JSON
    FE-->>CD: rendered HTML + JSON island
    CD-->>U: HTTPS response (gzip/zstd)
```

Key middleware lives in [backend/app/__init__.py:33-205](../../backend/app/__init__.py#L33-L205) in this exact order: gzip → request logging → body-size cap → security headers → CORS. Order matters: the body-size limit must run before any handler reads the stream; the security-headers middleware mutates outgoing responses so it wraps the handler stack.

**Auth.** JWT bearer tokens via `python-jose`. Access tokens are short-lived; refresh uses an HttpOnly cookie protected by a CSRF guard that requires `X-Requested-With: XMLHttpRequest` — that's why the header is whitelisted in CORS at [backend/app/__init__.py:200-204](../../backend/app/__init__.py#L200-L204). Dependency `get_current_user` ([backend/app/api/deps.py](../../backend/app/api/deps.py)) decodes the token and loads the user. WebSocket auth is special: browsers cannot set headers on `WebSocket` upgrades, so the JWT is smuggled through `Sec-WebSocket-Protocol` and validated in [backend/app/api/v1/runs.py:940-1010](../../backend/app/api/v1/runs.py#L940-L1010).

**Rate limiting.** Fixed-window counters in `redis-cache` via [backend/app/core/rate_limit.py:72-158](../../backend/app/core/rate_limit.py#L72-L158). Different keys per surface: `rl:login:{ip}` (5/15min), `rl:run:{user_id}` (10/min), `rl:ws:{user_id}` (20/min), etc. Limits are enforced as FastAPI dependencies on the relevant routes so they run after auth but before the handler body.

**CORS.** `ALLOWED_ORIGINS` is configured per environment ([backend/app/config.py](../../backend/app/config.py)); credentials enabled, methods limited to the verbs the API uses, headers whitelisted to `Content-Type`, `Authorization`, `X-Requested-With`. The widget embed routes (`/api/v1/widget/embed/*`) are special — `_SecurityHeadersMiddleware` swaps in `Content-Security-Policy: frame-ancestors *` so customers can embed the chat widget on their own domains ([backend/app/__init__.py:116-141](../../backend/app/__init__.py#L116-L141)).

---

## 4. Async execution path — agent run

The interesting flow. A chat send (`POST /api/v1/chat/sessions/{id}/messages`) is end-to-end:

```mermaid
sequenceDiagram
    actor U as Browser
    participant FE as Nuxt
    participant BE as FastAPI
    participant PG as Postgres
    participant RB as redis-broker
    participant W as Celery worker
    participant LLM as LLM provider
    participant TOOL as Tool (HTTP / KB / MCP)
    participant RP as redis-pubsub

    U->>FE: send message
    FE->>BE: POST /chat/sessions/{id}/messages
    BE->>PG: INSERT user_msg, assistant_msg(empty), Run(pending)
    BE->>PG: COMMIT
    BE->>RB: run_chat_message_task.delay(assistant_msg.id)
    BE-->>FE: 201 {user_message, assistant_message, run_id}
    FE->>BE: WS /api/v1/runs/{run_id}/ws (JWT in subprotocol)
    BE->>RP: SUBSCRIBE run:{run_id}

    W->>RB: BRPOP queue=agent_runs
    W->>W: asyncio.run(_execute(...))<br/>per-loop engine + redis
    W->>PG: SELECT Run, Agent, User (joined)
    W->>PG: reserve credits (UPDATE ... WHERE credits >= cost RETURNING)
    W->>PG: COMMIT (Run.status = RUNNING)
    W->>RP: PUBLISH status_change
    RP-->>BE: forward
    BE-->>FE: ws send

    W->>LLM: embed task (embedding provider, best-effort)
    W->>PG: memory.recall + kb.recall (pgvector, best-effort)
    loop step <= max_steps
        W->>LLM: messages + tool schemas
        LLM-->>W: text + tool_calls
        W->>RP: PUBLISH step_start / tool_call
        opt tool_calls
            W->>TOOL: execute(args)
            TOOL-->>W: result
            W->>RP: PUBLISH tool_result
        end
    end

    W->>PG: update Run (status, result, tokens, cost, duration)
    W->>PG: confirm credit reservation (type=deduction)
    W->>PG: memory.store(result + embedding)
    W->>PG: _finalize_chat_message (assistant_msg.content = result)
    W->>PG: COMMIT
    W->>RP: PUBLISH done

    RP-->>BE: forward done
    BE-->>FE: ws send done; close
    FE->>BE: GET /chat/sessions/{id}/messages (refetch)
    BE-->>FE: assistant message with final content
```

**Why this is dispatched, not awaited.** The HTTP request returns in <100 ms with `run_id` and IDs of both pending messages. The actual work (LLM streaming + tool execution) runs in a worker for 10–600 s and streams progress over a WebSocket subscribed to a Redis pubsub channel named `run:{run_id}`. The HTTP cycle never blocks on the LLM.

**Commit-before-done — the race we just fixed.** The worker writes the final assistant message text to `ChatMessage.content` via `_finalize_chat_message`, then `await db.commit()`, then `await emit("done", ...)`. The ordering is enforced at [backend/app/workers/tasks.py:390-396](../../backend/app/workers/tasks.py#L390-L396) (the writes) and [backend/app/workers/tasks.py:404-410](../../backend/app/workers/tasks.py#L404-L410) (the commit immediately followed by emit). The reason: the frontend listens for `done` and *refetches* the chat session to render the assistant turn. If `emit("done")` raced ahead of `commit`, the refetch read the empty placeholder row, the UI rendered a blank bubble, and the message looked lost until a manual reload. The fix is one line of ordering — re-introducing the race is the easiest way to break chat.

**Tool execution.** Tools are instantiated *fresh per run* via `get_tools_async` → `_FACTORIES[name]()` ([backend/app/tools/registry.py:26-45](../../backend/app/tools/registry.py#L26-L45), and the factory call at [backend/app/tools/registry.py:325](../../backend/app/tools/registry.py#L325)). Each tool gets `set_run_context(run_id, user_id)` so it can attribute uploads, audit-log, and emit progress. Custom user-defined tools and remote MCP server tools are loaded lazily in the same call.

**LLM streaming.** `app.core.llm_router.stream_llm` fans out to provider adapters in `app/core/providers/`. The engine emits granular events (`step_start`, `llm_chunk`, `tool_call`, `tool_result`, `step_end`) so the chat UI can render a live "thinking + tool" timeline (see commit `a08d10c`).

---

## 5. Why this architecture

**Why Celery, not FastAPI BackgroundTasks.** `BackgroundTasks` run inside the same worker process as the HTTP handler — they share its memory, its event loop, and its lifecycle. An agent run is 30 s–10 min of LLM + HTTP I/O, frequently 5–50 MB of working set, and must survive an API redeploy. Putting that in `BackgroundTasks` would (a) starve the request workers, (b) lose all in-flight work on rolling restart, and (c) make horizontal scaling of "API surface" and "agent execution" the same knob. Celery gives us `task_acks_late=True` + `task_reject_on_worker_lost=True` ([backend/app/workers/celery_app.py:38-43](../../backend/app/workers/celery_app.py#L38-L43)) for at-least-once delivery, plus per-queue concurrency tuning (`agent_runs` deserves more CPU than `notifications`).

**Why three Redis instances.** They have incompatible eviction/persistence requirements:
- **redis-cache** — `allkeys-lru`, no persistence, 256 MB. Loss of a key is fine; bounded memory is what matters.
- **redis-broker** — `noeviction`, AOF `everysec`, 512 MB. *Cannot* evict a queued task (silent data loss). AOF survives container restart so scheduled jobs are not lost (PRODUCTION_AUDIT CRIT-DEPLOY-3).
- **redis-pubsub** — `noeviction`, no persistence. Pubsub messages are inherently transient (fire-and-forget); persisting them is pointless, but evicting them mid-broadcast would corrupt a run's event stream. 128 MB headroom.

Co-locating these in one instance would mean picking one bad combination of `maxmemory-policy` + persistence. Splitting also gives each its own connection ceiling and failure domain.

**Why PgBouncer.** Async SQLAlchemy keeps connections open for the lifetime of an `AsyncSession`. A long-running agent run holds a session across LLM calls (FIXME flagged at [backend/app/workers/tasks.py:142-148](../../backend/app/workers/tasks.py#L142-L148)). With a 4-worker × 100-connection ceiling, that pegs Postgres at idle-in-transaction connections. PgBouncer in `transaction` mode multiplexes thousands of client connections onto ~100 backend ones, and absorbs the connection churn from the worker's per-asyncio-loop engine recreation (see invariant below).

**Why pgvector (not a separate vector DB).** Retrieval needs *hybrid* search — keyword (full-text) + semantic (vector) fused and reranked — and must respect the same ownership filters as everything else. In Postgres that is one SQL statement joining `kb_chunks` to its documents and knowledge bases; deleting a document removes its vectors in the same transaction; backups, pooling and monitoring are the ones we already run. Self-hosted ChromaDB could not do sparse/BM25 hybrid search (a Chroma Cloud feature), needed a second store kept in sync, and a separate backup sidecar. Recall stays best-effort — if the embedding provider is down the run proceeds with degraded context. Rationale and trade-offs: [docs/RAG_REPLACES_FINE_TUNING_PLAN.md](../RAG_REPLACES_FINE_TUNING_PLAN.md).

**Why Caddy, not nginx.** Two reasons: (1) automatic Let's Encrypt provisioning is a one-line config (`email`), no certbot sidecar; (2) the Caddyfile is ~45 lines vs the nginx equivalent's ~120 ([infra/Caddyfile](../../infra/Caddyfile)). We don't need nginx's plugin ecosystem — we proxy two upstreams and terminate TLS. WebSocket upgrade works without special-case `Upgrade` headers.

---

## 6. Boundaries — what is NOT in this repo

- **LLM providers.** Anthropic, OpenAI, Google Gemini calls are HTTPS to provider-managed endpoints. We hold credentials (platform-wide or BYOK), assemble messages, and parse responses; the model weights are theirs.
- **Stripe.** Subscriptions, checkout sessions, webhook signature verification all roundtrip to Stripe. Credits are *our* concept; payment processing is theirs.
- **OAuth providers.** Google / GitHub login (when enabled) redirect to the provider. We only see the callback with the auth code.
- **Email transport.** SMTP/relay (SendGrid, SES) is external — `aiosmtplib`/HTTPS APIs only.
- **MCP servers.** User-configured Model Context Protocol servers are remote HTTP endpoints loaded at run time via `McpToolExecutor` ([backend/app/tools/registry.py:244-304](../../backend/app/tools/registry.py#L244-L304)).
- **Object storage.** S3 / R2 / B2 for user uploads and backups is configured by env (`AWS_BACKUP_BUCKET`, `AWS_S3_ENDPOINT_URL`).
- **TLS certificate issuance.** Let's Encrypt — Caddy talks ACME to LE.

If any of these are flaky, the platform degrades but does not crash: LLM errors are classified and surfaced as run failures with credits released; Stripe webhook failures retry; missing MCP servers are skipped.

---

## 7. Key invariants

Anyone touching these areas must respect the following. Each is load-bearing; violating it has caused (or will cause) a production incident.

1. **`emit("done")` must come AFTER `db.commit()` in the worker.** Frontend refetches on `done`; emitting first races the commit and the UI sees a blank assistant bubble. See the ordering at [backend/app/workers/tasks.py:390-396](../../backend/app/workers/tasks.py#L390-L396) and the explanatory comment at [backend/app/workers/tasks.py:406-410](../../backend/app/workers/tasks.py#L406-L410).

2. **Module-level engine and Redis client in the worker must be rebuilt per asyncio loop.** Each `run_agent_task` invocation calls `asyncio.run(_execute(...))`, which creates and tears down its own loop. asyncpg `Protocol` objects and aioredis sockets register callbacks on the loop that created them; reusing them on a fresh loop crashes mid-query with `got Future attached to a different loop`. The guards live in `_get_session_factory` ([backend/app/workers/tasks.py:68-101](../../backend/app/workers/tasks.py#L68-L101)) and `_get_redis` ([backend/app/workers/tasks.py:49-65](../../backend/app/workers/tasks.py#L49-L65)) — both compare `id(asyncio.get_running_loop())` to a stored loop id and discard the cached client if it changed. The engine uses `NullPool` for the same reason; connection pooling is delegated to PgBouncer.

3. **Image content blocks must go through the multimodal payload, not the chat history string.** The engine detects image attachments and routes them via `_build_message_with_attachments` and the model-selection branch at [backend/app/core/engine.py:240-258](../../backend/app/core/engine.py#L240-L258). Stuffing image data into the text history bypasses provider-specific multimodal encoding, silently breaks vision models, and blows the token budget (the pre-flight check at lines 252–258 will reject the run if images alone exceed `_MAX_HISTORY_TOKENS`).

4. **Tools must instantiate fresh per run.** `_FACTORIES` stores *classes*, not instances ([backend/app/tools/registry.py:26-45](../../backend/app/tools/registry.py#L26-L45), instantiated at [backend/app/tools/registry.py:325](../../backend/app/tools/registry.py#L325)). Caching instances leaks per-run state — e.g. `EmailSendTool._send_count` (per-run rate limit), uploads attributed to the wrong run, audit trails crossing tenant boundaries. The factory pattern is a hard requirement; never refactor it to a singleton.

---

### Where to read next

- Sync API surface: [backend/app/api/v1/](../../backend/app/api/v1/) — one router per resource
- Engine internals: [backend/app/core/engine/](../../backend/app/core/engine/) — `core` (AgentEngine.run: setup, deadline, checked answer), `loop` (the step loop), `tool_setup` / `tool_executor` (a run's tools and running one step's calls), `approval` (pausing on an approval, waiting inline), `context` (system prompt, opening messages, history budget), `attachments`, `llm_call`, `state`; the package docstring lists them
- Worker tasks: [backend/app/workers/tasks/](../../backend/app/workers/tasks/) — one module per domain (`agent_run`, `run_prepare`, `run_finish`, `chat`, `kb_ingest`, `recovery`, `retention`, …; shared connections and the clock in `infra`), [backend/app/workers/celery_app.py](../../backend/app/workers/celery_app.py)
- LLM routing + adapters: [backend/app/core/llm_router.py](../../backend/app/core/llm_router.py), [backend/app/core/providers/](../../backend/app/core/providers/)
- Production hardening notes: [docs/PRODUCTION_AUDIT.md](../PRODUCTION_AUDIT.md)
- Deployment: [docs/DEPLOY.md](../DEPLOY.md)
