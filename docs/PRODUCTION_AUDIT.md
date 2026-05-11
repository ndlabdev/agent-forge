# AgentForge — Production Readiness Audit

> Conducted: 2026-05-11
> Reviewers: 4 parallel agents (Database/Performance, Security, Reliability/Code Quality, Frontend/Deployment)
> Status: **NOT production-ready** — 12 deploy blockers identified

---

## Executive Summary

| Severity | Count | Categories |
|---|---|---|
| 🔴 **Critical (deploy blockers)** | 12 | Deploy infra (5), Security (4), Reliability (3) |
| 🟡 **Important (fix soon after launch)** | ~30 | DB perf, caching gaps, security hardening, reliability |
| 🟢 **Polish / optimization** | ~25 | Code organization, magic numbers, types |

**Verdict:** Do NOT ship until the 12 Critical items are resolved. After Critical, you have a stable v1; the Important list should be worked through in the first 2-4 sprints post-launch.

---

## 🔴 Section 1 — Critical (Deploy Blockers)

### 1.1 Deployment / Infrastructure (5)

#### CRIT-DEPLOY-1: Frontend missing from production compose
**File:** `docker-compose.prod.yml` (no frontend service)
**Issue:** Frontend only exists in `docker-compose.override.yml:50-62` running `oven/bun:1-alpine` with `bun install && bun run dev` (development hot-reload). Production has no UI at all.
**Fix:**
- Create `frontend/Dockerfile` (multi-stage: `oven/bun` build → `node` runtime serving `.output/server`)
- Add `frontend` service to `docker-compose.prod.yml` with healthcheck, resource limits, restart policy
- Verify `cdnURL` config (`nuxt.config.ts:31-35`) works with the build output

#### CRIT-DEPLOY-2: No HTTPS / TLS termination
**File:** `docker-compose.yml`, `docker-compose.prod.yml`
**Issue:** Backend port `8000` exposed raw. JWT tokens travel in plain HTTP through any intermediate network. Access cookie has no `secure: true` flag either.
**Fix:**
- Add `caddy` or `traefik` service as reverse proxy with auto-TLS (Let's Encrypt)
- Bind backend/frontend to internal Docker network only, expose 80/443 via proxy
- Set `secure: !isDev` on the access-token cookie in [useApi.ts:64](frontend/app/composables/useApi.ts)

#### CRIT-DEPLOY-3: Redis broker has no persistence
**File:** `docker-compose.yml:65-72` (and prod variant)
**Issue:** All three Redis instances run `--save "" --appendonly no`. The `redis-broker` instance holds Celery task queue, pubsub state, scheduled jobs. Container restart drops all in-flight tasks.
**Fix:**
- Add `redis_broker_data` named volume
- Run broker with `--appendonly yes --appendfsync everysec`
- Keep cache instance ephemeral (it's a cache)

#### CRIT-DEPLOY-4: Secrets stored in cleartext .env
**File:** `.env.example`, `docker-compose.yml:4` (`env_file: .env`)
**Issue:** `JWT_SECRET_KEY`, `POSTGRES_PASSWORD`, `STRIPE_SECRET_KEY`, all LLM API keys sit in plaintext file on disk. No secrets rotation, no encryption at rest.
**Fix:**
- Use Docker secrets (compose v3.7+) for prod
- Or move to managed secret store (AWS Secrets Manager / GCP Secret Manager / HashiCorp Vault)
- Document key rotation procedure (especially `JWT_SECRET_KEY` — see CRIT-SEC-3 below)

#### CRIT-DEPLOY-5: No database backup strategy
**File:** N/A (missing)
**Issue:** Postgres has no automated backup. `DATABASE_READ_URL` placeholder hints at read replica but not wired. Single point of total data loss.
**Fix:**
- Add `pg_dump` cron sidecar OR managed PG with snapshot policy
- Document RPO (recovery point) / RTO (recovery time) targets
- Verify backup restore actually works (untested backups = no backups)

---

### 1.2 Security (4)

#### CRIT-SEC-1: Cross-tenant secret leak in custom tools
**File:** [backend/app/tools/custom_tool_executor.py:149-152](backend/app/tools/custom_tool_executor.py#L149)
**Issue:** `_resolve_secrets()` filters `Secret.user_id == user OR Secret.org_id IS NOT NULL`, decrypting **any organization's secrets** regardless of membership.
**Attack:** Any Pro/Business user with a custom tool can name `{{STRIPE_KEY}}` and exfiltrate other orgs' secrets via outbound HTTP.
**Fix:**
```python
# Load user's active org first, then constrain:
where = or_(
    Secret.user_id == user_id,
    Secret.org_id == user_active_org_id,  # not "IS NOT NULL"
)
```

#### CRIT-SEC-2: Markdown sanitizer regex bypass + XSS-exfiltrable token
**Files:** [frontend/app/composables/useMarkdown.ts](frontend/app/composables/useMarkdown.ts), [frontend/app/composables/useApi.ts:60-72](frontend/app/composables/useApi.ts#L60)
**Issue:** Hand-rolled regex sanitizer for LLM HTML output misses many vectors: `<svg onload=...>`, `<math><mtext>`, mutation XSS, base tag, `formaction`/`action` attributes, SVG `xlink:href`, CSS expressions. Combined with JWT access token in non-httpOnly cookie → full account takeover via prompt-injected response.
**Fix:**
- Replace regex sanitizer with **DOMPurify** (allowlist-based, not currently in `package.json`)
- Move access token to **in-memory only** (refresh cookie is already httpOnly)
- Set `secure: !isDev, sameSite: 'strict'` on any remaining cookies

#### CRIT-SEC-3: Platform webhook secret stored plaintext
**File:** [backend/app/models/platform_key_webhook.py:29](backend/app/models/platform_key_webhook.py#L29)
**Issue:** `secret: Mapped[str]` saved without encryption, unlike `agent_webhook.callback_secret`. DB dump leaks all webhook signing secrets → attacker can forge events to subscribers.
**Fix:** Use `encrypt_api_key()` at write in `platform_keys.py:305`, decrypt at sign time. Migrate existing rows.

#### CRIT-SEC-4: JWT secret has no rotation / no `kid` header
**File:** [backend/app/utils/security.py:34](backend/app/utils/security.py#L34)
**Issue:** Single static `JWT_SECRET_KEY`. Compromise = forge any token until manual rotation invalidates **everyone's** sessions. No graceful key rotation path.
**Fix:** Add `kid` (key ID) header to JWTs. Maintain a keyring (current + 1-2 prior keys for grace period). Auto-rotate via env or secret manager.

---

### 1.3 Reliability (3)

#### CRIT-REL-1: Workflow credit leak on parent crash
**File:** [backend/app/workers/tasks.py:893-905](backend/app/workers/tasks.py#L893)
**Issue:** `_execute_workflow_inner` creates child runs and calls `_execute_inner` inline; each child reserves+confirms credits independently. If `_execute_workflow_inner` crashes mid-workflow (after some steps confirmed), there is no compensation.
**Fix:** Track child txns at workflow level. In a try/finally, refund credits for unstarted steps if parent fails. Add a background reconciler for orphaned reservations.

#### CRIT-REL-2: Celery autoretry causes double-billing
**File:** [backend/app/workers/tasks.py:90-100, 750-760](backend/app/workers/tasks.py#L90)
**Issue:** `run_agent_task` and `run_workflow_task` both have `autoretry_for=(ConnectionError, OSError)`, `max_retries=3`. If a transient error (e.g., Redis pubsub failure) is raised AFTER credits are deducted and the engine ran successfully, Celery retries the whole task → second reservation + second engine run.
**Fix:**
- Add idempotency check at top of `_execute_inner`: if `run.status in TERMINAL` → return immediately
- Wrap pubsub `_emit` calls in try/except so they don't propagate up as retryable
- Consider switching to `acks_late=True, reject_on_worker_lost=False` (currently `True` causes re-enqueue on SIGKILL)

#### CRIT-REL-3: Stale per-process caches
**Files:** [llm_router.py:40](backend/app/core/llm_router.py#L40), [tools/registry.py:52](backend/app/tools/registry.py#L52)
**Issue:** In-memory `_cache` for AI models and tools is **per-process**. Each FastAPI worker and Celery worker has its own copy → `invalidate_model_cache()` called from admin endpoint affects only ONE process. After admin updates a model, other workers serve stale data for up to 5min.
**Fix:** Move to Redis with pubsub invalidation channel. All workers subscribe to `cache:invalidate` channel and clear local cache on message.

---

## 🟡 Section 2 — Important (Fix Soon After Launch)

### 2.1 Database Performance

| ID | Issue | File | Fix |
|---|---|---|---|
| DB-1 | Connection pool overcommit | `core/database.py:20-26` | `pool_size=5-10`, enforce PgBouncer in prod |
| DB-2 | Engine holds DB session for 30s-10min during LLM/tool calls | `workers/tasks.py:120-385` | Commit + close before `engine.run`, reopen for writes only |
| DB-3 | Admin user list does full-table GROUP BY for agent/run counts every request | `api/admin/users.py:69-93` | Push filters into subqueries OR maintain counter columns |
| DB-4 | Analytics: 5 sequential queries per dashboard load, no cache | `api/v1/analytics.py:69-205` | Redis cache 60-300s by `(user_id, period, range)` |
| DB-5 | `/runs` list computes status counts + total via GROUP BY each call | `api/v1/runs.py:583-693` | Add `include_counts` param OR Redis cache 5-30s |
| DB-6 | Admin OFFSET pagination uncapped — page=10000 scans 1M rows | `api/admin/*.py` | Cap `page * limit ≤ 100k`, use keyset cursor for deep pages |
| DB-7 | Agent templates hit DB every list call (static catalog) | `api/v1/agent_templates.py:28` | Redis cache 1h, invalidate on admin write |
| DB-8 | Marketplace count query on every page request | `api/v1/marketplace.py:55-94` | Cache count 10-60s by filter combo |
| DB-9 | Missing index on `approval_requests.agent_id` | `models/approval_request.py:21-23` | Add `Index("idx_approvals_agent", "agent_id")` |
| DB-10 | `credit_transactions` composite index missing | `models/credit_transaction.py:14` | Add `(org_id, created_at)` composite |
| DB-11 | `runs.idx_runs_model_used` single-col, poor selectivity | `models/run.py:38` | Drop or replace with `(user_id, model_used, created_at)` |
| DB-12 | Email digest does 10k+1 query for 10k users | `workers/tasks.py:1313-1336` | Single GROUP BY join over runs+users |
| DB-13 | Migrations don't use `CONCURRENTLY` | All `alembic/versions/*.py` | `create_index(postgresql_concurrently=True)` + autocommit block |
| DB-14 | `usage_alerts` has redundant unique + index | `models/usage_alert.py` | Drop extra `idx_usage_alerts_user` |
| DB-15 | `Agent.tools.contains([...])` JSONB queries without GIN index | `api/v1/agents.py:90` | Add `Index(... postgresql_using="gin")` |
| DB-16 | `process_due_schedules` Redis lock 120s + work may exceed | `workers/tasks.py:1041, 1085` | `SELECT … FOR UPDATE SKIP LOCKED` per row OR set `expires=55` in beat |
| DB-17 | Celery `task_time_limit=660s` global; some tasks (KB ingest, FT poll) longer | `workers/celery_app.py:32-33` | Per-task `time_limit` decorator |

### 2.2 Caching gaps (data NOT in Redis but should be)

| Resource | Why cache | Suggested TTL | Invalidation |
|---|---|---|---|
| AI models registry | Static, read every request | 1h | Pubsub on admin update |
| Tools registry | Static | 1h | Pubsub on admin update |
| Agent templates | Static catalog | 1h | On admin write |
| `/analytics/overview` | Expensive aggregate | 60-300s | TTL only |
| `/runs/stats` counts | GROUP BY hot path | 5-30s | TTL only |
| Marketplace counts | Pagination total | 10-60s | TTL only |
| User active session count | Concurrent check | 5s | TTL only |
| Per-tier limits config | Read every request | 5min | On admin update |

### 2.3 Security Hardening

| ID | Issue | File | Fix |
|---|---|---|---|
| SEC-H1 | `TRUSTED_PROXIES + X-Forwarded-For` spoofable for rate-limit bypass | `core/rate_limit.py:48-52` | Parse XFF right-to-left, strip trusted hops |
| SEC-H2 | `/auth/set-password` allows OAuth account to bypass 2FA | `api/v1/auth.py:363` | Require TOTP if `totp_enabled`, revoke other tokens |
| SEC-H3 | Python `hash(str(user_id))` for advisory lock — salted per-process | `api/v1/webhooks.py:453` | Use `func.hashtext(user_id)` like widgets |
| SEC-H4 | `get_run_trace` debug exposes resolved secret values in tool headers | `api/v1/runs.py:266-317` | Strip values matching secret-name set |
| SEC-H5 | `{**secret_values, **kwargs}` — user kwargs win, overrides secrets | `tools/custom_tool_executor.py` | Reverse: `{**kwargs, **secret_values}` |
| SEC-H6 | Stack traces / `str(exc)` returned to clients | `mcp_servers.py:403`, `runs.py:249`, `chat.py:447`, `ab_testing.py:337` | Route everything through `sanitize_error()` |
| SEC-H7 | No CSRF on refresh-cookie endpoint | `_auth_helpers.py:22-31` | Require X-CSRF header for cookie path |
| SEC-H8 | OAuth state Redis-wide reusable, no PKCE | `api/v1/auth.py:498-622` | Bind state to nonce cookie, add PKCE for Google |
| SEC-H9 | Webhook SSRF check at config time only, DNS rebind possible at send | `api/v1/webhooks.py:142` + `workers/tasks.py:676-714` | Re-check SSRF at send time; pin resolved IP via httpx transport |
| SEC-H10 | Sandbox doesn't block custom/MCP tools (only built-in side-effect tools) | `api/v1/runs.py:432-462` | Force-empty `custom_tools`/`mcp_servers` lists in sandbox |
| SEC-H11 | S3 presigned URL `ResponseContentDisposition` not quote-escaped | `utils/storage.py` (`generate_download_url`) | Quote-escape filename in disposition header |
| SEC-H12 | `database_query` tool keyword-regex SQL filter; bypassable via CTE | `tools/database_query.py` | Use read-only DB role as defense-in-depth |
| SEC-H13 | Widget can be DoS-amplified to drain owner credits | `api/v1/widgets.py` | Add per-owner rate limit `rl:widget_owner:{user_id}` |

### 2.4 Code Reliability

| ID | Issue | File | Fix |
|---|---|---|---|
| REL-1 | `asyncio.gather` no `return_exceptions` — KB failure kills run | `core/engine.py:268` | `return_exceptions=True`, treat as empty |
| REL-2 | `_poll_fine_tune_jobs` shares DB session across concurrent coroutines | `workers/tasks.py:1951` | Per-poll session OR sequential |
| REL-3 | `_get_session_factory()` `dispose(close=False)` leaks connections on loop change | `workers/tasks.py:72` | `close=True` |
| REL-4 | `_finalize_chat_message` ORM `+= 1` not atomic | `workers/tasks.py:2519-2525` | Use `update().values(... = X + 1)` |
| REL-5 | Batch task `asyncio.sleep(2) × 90` — worker starvation | `workers/tasks.py:2439-2443` | Use Celery chord/canvas or pubsub |
| REL-6 | A/B test mutates ORM Agent then commits → DB persists variant prompt | `workers/tasks.py:2152-2158, 2219` | `db.expunge(agent)` before mutation |
| REL-7 | No Sentry/Datadog/error tracker integration | (missing) | Add `sentry-sdk` with FastAPI + Celery integrations |
| REL-8 | `request_id_var` not propagated into Celery tasks | `workers/tasks.py` | Set `request_id_var.set(f"run-{run.id}")` in `_execute_inner` |
| REL-9 | `circuit_breaker._before()` private method reached into | All `providers/*_adapter.py` | Move stream-aware context into `CircuitBreaker.stream()` |
| REL-10 | Concurrent-run check uses Python `hash()` (per-process salted) | `api/v1/webhooks.py:453` | Use `func.hashtext` consistently |

### 2.5 Frontend / Deployment

| ID | Issue | File | Fix |
|---|---|---|---|
| FE-1 | `middleware/admin.ts` uses legacy `is_admin` boolean, not RBAC roles | `frontend/app/middleware/admin.ts:11` | Migrate to `roles`/`permissions` check |
| FE-2 | WebSocket token via `?token=` query string | `composables/useWebSocketBase.ts:26` | Use WS subprotocol auth or short-lived ticket |
| FE-3 | `forceLogout()` typing — `Promise<T>` may return undefined | `composables/useApi.ts:172` | Mark `: never` properly or rethrow |
| FE-4 | Approvals poll every 5s even when tab hidden | `queries/useApprovals.ts:10,20` | Pause when `document.hidden` OR switch to WS |
| FE-5 | `useChat.ts` raw string keys bypass `queryKeys` registry | `queries/useChat.ts:63,76,104` | Add `queryKeys.chat.all` |
| FE-6 | No global error boundary / SEO meta tags | `app.vue:1-7` | Add `useHead()` titleTemplate, default meta |
| FE-7 | `deep: true` watchers on reactive forms | `ScheduleModal.vue:46-48`, `LiveStream.vue:15` | Document size limit OR migrate to specific watchers |
| FE-8 | No `lint-staged`/`husky` — lint only manual | `package.json` | Add pre-commit hook |
| FE-9 | Backend Dockerfile single-stage, no `.dockerignore` | `backend/Dockerfile` | Multi-stage + `.dockerignore` |
| FE-10 | Migrations not auto-applied on deploy | `Makefile:49-56` | Alembic upgrade as init container OR backend entrypoint |
| FE-11 | No Prometheus/Grafana service in compose | docker-compose | Add monitoring stack |
| FE-12 | No rolling deploy / blue-green strategy | (missing) | Document rollback procedure |
| FE-13 | `chromadb` healthcheck uses `curl` which may not be in image | `docker-compose.yml:114` | Verify or replace with `wget`/`nc` |

---

## 🟢 Section 3 — Polish / Optimization

| ID | Issue | File |
|---|---|---|
| POL-1 | Split 2588-LOC `tasks.py` per-task module | `backend/app/workers/tasks.py` |
| POL-2 | Hardcoded magic numbers: `_ALERT_COOLDOWN`, `_MAX_NOTIFICATIONS`, `MAX_EXECUTIONS`, `MAX_CONSECUTIVE_ERRORS` | Various |
| POL-3 | `byok_clients` LRU keyed by hash prefix (16 hex chars) | `providers/*_adapter.py` |
| POL-4 | `delete_run_files`/`read_*_file` use `asyncio.run()` inside thread | `utils/storage.py:405-471` |
| POL-5 | Inline HTML in `_send_email_digests` (extract to Jinja template) | `workers/tasks.py:1373-1415` |
| POL-6 | `UPLOAD_ALLOWED_TYPES` ≠ `IMAGE_CONTENT_TYPES` (image/gif mismatch) | `config.py:45-53`, `engine.py:610` |
| POL-7 | No config validation for Stripe/Resend at startup | `config.py` |
| POL-8 | Notification pruning runs inline per-run (move to daily maintenance) | `workers/tasks.py:617-630` |
| POL-9 | `_KB_SAFE_ERRORS` type→message map redundant with `sanitize_error` | `workers/tasks.py:1172-1185` |
| POL-10 | SPA mode kills SEO for marketplace/developer pages | `nuxt.config.ts:12` |
| POL-11 | No virtualized list for infinite scroll (OOM risk on large orgs) | `useRunsQuery` usage |
| POL-12 | No i18n module — hardcoded English everywhere | All UI |
| POL-13 | No PWA / service worker | (missing) |
| POL-14 | `types/admin.ts:357 steps: any[]` | `types/admin.ts:357` |
| POL-15 | Unique constraint missing on `(chat_messages.session_id, sequence)` | `models/chat.py` |
| POL-16 | Migration version filenames inconsistent (Alembic random vs human) | `alembic/versions/*` |
| POL-17 | OAuth: WebSocket origin check exact-match (no subdomain support) | `api/v1/runs.py:884` |
| POL-18 | `request_id` rate-limit uses in-process counter | `core/rate_limit.py:42` |
| POL-19 | `User.totp_secret` PBKDF2 slow on every 2FA login | `utils/crypto.py` |
| POL-20 | Add `relationship(lazy="raise")` defaults to fail loud on accidental N+1 | All models |

---

## Appendix A — File Index of Critical Findings

| Path | Issue |
|---|---|
| `docker-compose.prod.yml` | CRIT-DEPLOY-1 (no frontend) |
| `docker-compose.yml` | CRIT-DEPLOY-2, CRIT-DEPLOY-3 |
| `.env.example` | CRIT-DEPLOY-4 |
| `backend/app/tools/custom_tool_executor.py:149` | CRIT-SEC-1 |
| `frontend/app/composables/useApi.ts:60` | CRIT-SEC-2 (token cookie) |
| `frontend/app/composables/useMarkdown.ts` | CRIT-SEC-2 (sanitizer) |
| `backend/app/models/platform_key_webhook.py:29` | CRIT-SEC-3 |
| `backend/app/utils/security.py:34` | CRIT-SEC-4 |
| `backend/app/workers/tasks.py:893` | CRIT-REL-1 |
| `backend/app/workers/tasks.py:90, 750` | CRIT-REL-2 |
| `backend/app/core/llm_router.py:40` | CRIT-REL-3 |
| `backend/app/tools/registry.py:52` | CRIT-REL-3 |

---

## Appendix B — Recommended Fix Order

**Sprint 0 (pre-launch, ~1 week):**
1. CRIT-DEPLOY-1, CRIT-DEPLOY-2 (Dockerfile + TLS) — without these, no production exists
2. CRIT-DEPLOY-4 (Secrets management) — sets the foundation for everything else
3. CRIT-DEPLOY-3 (broker persistence) — prevents task loss
4. CRIT-SEC-1 (secret cross-tenant leak) — actively exploitable
5. CRIT-SEC-2 (XSS + token cookie) — defense in depth
6. CRIT-SEC-3 (webhook secret encrypt) — DB dump protection
7. CRIT-REL-1, CRIT-REL-2 (credit safety)
8. CRIT-DEPLOY-5 (DB backups)
9. CRIT-REL-3 (cache invalidation)
10. CRIT-SEC-4 (JWT rotation infrastructure)

**Sprint 1 (post-launch, ~2 weeks):**
- DB-1, DB-2 (connection pool + session lifecycle) — these will hurt under load
- SEC-H1, SEC-H2, SEC-H3 (rate-limit / 2FA / locks)
- REL-1, REL-2, REL-3 (engine resilience)
- DB caching (DB-4, DB-5, DB-7, DB-8)
- FE-1 (RBAC drift)

**Sprint 2 (~2 weeks):**
- Remaining Important
- Sentry integration
- Migration CONCURRENTLY policy
- Per-task code split

**Sprint 3+:**
- Polish items as time permits
