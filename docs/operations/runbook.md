# Production Operations Runbook

> Companion to [DEPLOY.md](../DEPLOY.md) (how to deploy) and [PRODUCTION_AUDIT.md](../PRODUCTION_AUDIT.md) (why things are wired this way).
> This file is the on-call cheat sheet — daily routine, incident triage, recovery, scaling, escalation.

The stack runs on a single Docker host fronted by Caddy (TLS, see [`infra/Caddyfile`](../../infra/Caddyfile)). Compose layout:

- `caddy` — TLS termination + reverse proxy on `:80/:443`
- `backend` — FastAPI (internal `:8000`), runs `alembic upgrade head` on boot under advisory lock
- `frontend` — Nuxt SSR (internal `:3000`)
- `postgres` + `pgbouncer` — DB + transaction pool (`docker-compose.yml:21-52`)
- `redis-broker` (AOF, `:512MB`) — Celery queue, the only stateful Redis
- `redis-cache` (`:256MB`, `allkeys-lru`) — session/object cache
- `redis-pubsub` (`:128MB`) — WebSocket fanout
- `worker` — Celery on queues `agent_runs,notifications,maintenance,default` (`--concurrency=4` in prod)
- `beat` — Celery scheduler (writes `/tmp/celerybeat-schedule`, healthcheck tails its mtime)
- `postgres-backup` — nightly `pg_dump` sidecar (`infra/postgres-backup/backup.sh`). RAG vectors (`kb_chunks`, `agent_memories.embedding`) live in Postgres (pgvector), so this one dump covers them.

All commands below assume you've run them from the repo root and prefixed with the prod overlay where relevant:

```bash
alias dcp='docker compose -f docker-compose.yml -f docker-compose.prod.yml'
```

---

## 1. Daily checks (5 min)

Run these every morning. If anything fails, jump to section 3.

| # | Check | Command / URL | Pass criteria |
|---|---|---|---|
| 1 | All services healthy | `dcp ps` | Every row `Up (healthy)`; no `Restarting` |
| 2 | Migration version current | `dcp exec backend alembic current` | Matches latest revision in `backend/alembic/versions/` |
| 3 | New Sentry issues | Sentry dashboard → AgentForge project | Zero new `error`-level issues since yesterday |
| 4 | Uptime / status page | Better Stack → AgentForge monitor | All checks green over last 24h |
| 5 | Stuck runs | see below | Count = 0 |

Stuck-runs query (a run that's been `running` more than 10 minutes is almost always a crashed worker or stalled LLM call):

```bash
dcp exec postgres psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c \
  "SELECT COUNT(*) FROM runs WHERE status='running' AND started_at < NOW() - INTERVAL '10 minutes'"
```

If > 0, list them with the query in section 9 and either re-queue or mark `failed` after confirming the worker has no trace of them.

---

## 2. Weekly checks (15 min)

Do these every Monday.

```bash
# 1. Verify last Postgres backup tarball
dcp exec postgres-backup ls -lh /backups | tail -5
docker volume inspect agentforge_postgres_backups

# 2. Review model lifecycle events (deprecations, retirements, price changes)
curl -s -H "Authorization: Bearer $ADMIN_JWT" \
  https://$APP_DOMAIN/api/v1/admin/ai-models/lifecycle/events?limit=50 | jq .

# 4. Review credits usage trend (top spenders, anomalies)
dcp exec postgres psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c \
  "SELECT date_trunc('day', created_at) AS day, SUM(amount) FROM credit_ledger
   WHERE created_at > NOW() - INTERVAL '7 days' GROUP BY 1 ORDER BY 1"

# 5. Update Docker images and restart
dcp pull
dcp up -d
```

Things to flag during the weekly:

- A backup file older than yesterday → the sidecar cron is dead, restart `postgres-backup`.
- `model_lifecycle/events` includes `deprecation` or `removed` → schedule a catalog refresh and update the default model preference.
- Daily credit spend trending toward Stripe payout — verify billing cycle is closing cleanly.

---

## 3. Common incidents

Triage table — symptom → likely cause → first diagnostic → fix.

| Symptom | Likely cause | Diagnostic | Fix |
|---|---|---|---|
| Backend returns 500 | Unhandled exception in handler | Sentry latest issue + `dcp logs --tail=200 backend` | If transient, `dcp restart backend`. If repeats, roll back deploy (DEPLOY.md §3). |
| Worker not processing tasks | Worker died, broker unreachable, or queue saturated | `dcp logs --tail=200 worker`; `dcp exec redis-broker redis-cli -a "$REDIS_PASSWORD" llen celery` | Restart worker. If queue depth keeps climbing, see scaling (§5). |
| WebSocket disconnects mid-run | Caddy idle timeout, backend OOM, or pubsub Redis down | `dcp logs caddy \| grep timeout`; `dcp ps redis-pubsub` | Caddy reverse-proxy already sets `read_timeout 600s` (`infra/Caddyfile:34-37`) — raise it if your runs are longer. Restart `redis-pubsub` if degraded. |
| Migration fails on deploy | New Alembic head conflicts, advisory lock stuck, irreversible data step | `dcp logs backend \| grep alembic` | Apply manually: `dcp run --rm backend alembic upgrade head -v`. If the lock is wedged, `dcp exec postgres psql -c "SELECT pg_advisory_unlock_all()"` in the backend session. |
| High Postgres CPU | Missing index, runaway analytics query, vacuum storm | `dcp exec postgres psql -c "SELECT query, calls, mean_exec_time FROM pg_stat_statements ORDER BY mean_exec_time DESC LIMIT 20"` | Add the missing index in a new Alembic migration; kill rogue session with `pg_terminate_backend(pid)`. |
| Redis OOM | Broker hit `maxmemory 512mb` (`docker-compose.yml:69`), `noeviction` policy refuses writes | `dcp exec redis-broker redis-cli -a "$REDIS_PASSWORD" INFO memory \| grep used_memory_human`; `LLEN celery` | Drain the queue by spinning more workers temporarily, then raise `--maxmemory` in compose. Never switch the broker to `allkeys-lru` — it would silently drop Celery tasks. |
| RAG recall degraded (runs answer without KB / memory context) | Embedding provider down or out of quota (`EMBEDDING_PROVIDER` key), or pgvector extension missing | Worker logs `recall_embed_failed` / `kb_recall_failed`; `GET /api/health` → `checks.vector`; KB documents stuck in `error` with "embedding service is temporarily unavailable" | Restore provider access (key / quota), then `dcp exec worker celery -A app.workers.celery_app.celery_app call reindex_rag` to embed anything missed. Runs keep working without RAG context meanwhile. |
| Stripe webhook stuck | Signing-secret mismatch, backend 5xx during webhook | Stripe Dashboard → Developers → Webhooks → endpoint → recent deliveries | Click "Resend" on each failed event; confirm `STRIPE_WEBHOOK_SECRET` matches dashboard. |
| Free-tier credits not refilling | Daily-credit grant skipped because `tier` or `stripe_customer_id` drifted | `SELECT email, tier, stripe_customer_id, credits FROM users WHERE email='…'` | Manually call the grant Celery task or correct the tier with a one-off SQL update; cross-check with Stripe customer in the dashboard. |

Always capture: timestamp, who paged, what changed, and the exact command that fixed it — drop it in the incident channel for postmortems.

---

## 4. Recovery procedures

### 4.1 Restore Postgres from backup

Backups live in the `postgres_backups` volume (`agentforge-YYYYMMDDTHHMMSSZ.sql.gz`). Restore drops and re-imports schema + data:

```bash
# 1. Stop writers so nothing competes with the restore
dcp stop backend worker beat

# 2. Pick a backup
dcp exec postgres-backup ls -lh /backups

# 3. Restore (decompress and pipe into psql)
gunzip -c /backups/agentforge-YYYYMMDD.sql.gz | \
  dcp exec -T postgres psql -U agentforge agentforge

# 4. Bring services back up
dcp up -d backend worker beat
```

If you're restoring from S3, copy the file into the `postgres_backups` volume first, or `aws s3 cp` then pipe directly.

Vectors restore with the dump (pgvector data is ordinary table data). If the embedding model changed since the backup, run `reindex_rag` afterwards (see §5) — rows embedded with another model are skipped at recall until re-embedded.

### 4.3 Rotate `JWT_SECRET_KEY` without forcing re-login

The application reads a primary key plus an optional keyring of previous keys. Strategy: add the new key first, keep the old one as `PREVIOUS`, let access tokens expire naturally.

```bash
# 1. In .env, promote NEW key, demote current key to previous
JWT_SECRET_KEY=<new-key>
JWT_SECRET_KEY_PREVIOUS=<old-key>

# 2. Roll backend, worker, beat (no DB restart needed)
dcp up -d backend worker beat

# 3. Wait one access-token TTL (default 15min). After that, all clients
#    are presenting tokens signed with the new key; refresh tokens that
#    still validate against the old key produce a new access token signed
#    with the new key on the next /auth/refresh round-trip.

# 4. After 24h (or one full refresh cycle), drop JWT_SECRET_KEY_PREVIOUS
#    and roll again.
```

See PRODUCTION_AUDIT §CRIT-SEC-4 for the upcoming `kid`-based keyring design.

### 4.4 Rotate `POSTGRES_PASSWORD`

```bash
# 1. Set the new password inside Postgres
dcp exec postgres psql -U agentforge -c \
  "ALTER USER agentforge WITH PASSWORD 'new_password'"

# 2. Update .env (POSTGRES_PASSWORD), then restart everything that connects
dcp up -d backend worker beat pgbouncer postgres-backup
```

The `postgres` container itself keeps running — only its consumers reconnect with the new credential. PgBouncer must be restarted so its server-side credential cache is rebuilt.

---

## 5. Scaling moves

Move when the metric is sustained for ≥ 1h, not on a single spike.

| Trigger | Action |
|---|---|
| DB CPU > 50% sustained | Upgrade Hetzner CPX31 → CPX41 (2× vCPU, 2× RAM). If still hot, move Postgres to Neon and point `DATABASE_URL` at it; pgbouncer can stay or be removed. |
| Worker queue depth > 100 sustained | Raise `--concurrency=4` to `8` in `docker-compose.prod.yml:173`; bump worker memory to 1Gi. Add a second worker service if one host can't fit the concurrency. |
| Storage volume > 80% full | Inspect `uploads_data`; archive old runs to S3 then `DELETE FROM runs WHERE created_at < NOW() - INTERVAL '180 days'` (cascades to messages/files). |
| Add second backend replica | `dcp up -d --scale backend=2`. Caddy load-balances automatically. **Always migrate first** — run `dcp run --rm backend alembic upgrade head` before scaling so both replicas see the same schema. |

---

## 6. Manual triggers

Common one-off operations.

```bash
# Force model lifecycle health check (default daily; rate-limited 3/5min)
curl -X POST -H "Authorization: Bearer $ADMIN_JWT" \
  https://$APP_DOMAIN/api/v1/admin/ai-models/lifecycle/health-check

# Force model catalog poll (default weekly)
curl -X POST -H "Authorization: Bearer $ADMIN_JWT" \
  https://$APP_DOMAIN/api/v1/admin/ai-models/lifecycle/catalog-poll

# Run Postgres backup right now (out-of-band of the 02:30 UTC cron)
dcp exec postgres-backup /usr/local/bin/backup.sh

# Re-embed RAG data missing a current-model vector (after a provider/model
# change, an embedding outage, or a restore). Idempotent; resumable.
dcp exec worker celery -A app.workers.celery_app.celery_app call reindex_rag

# Clean orphan uploads (auto-hourly via beat — see backend/app/workers/celery_app.py:60)
dcp exec worker celery -A app.workers.celery_app.celery_app call cleanup_orphan_uploads

# Promote a user to admin
dcp exec postgres psql -U agentforge -c \
  "UPDATE users SET is_admin=true WHERE email='you@email.com'"

# Force-expire all user sessions (logout everyone — emergency response)
dcp exec redis-cache redis-cli -a "$REDIS_PASSWORD" --scan --pattern 'session:*' | \
  xargs -r dcp exec -T redis-cache redis-cli -a "$REDIS_PASSWORD" DEL
```

The `cleanup_orphan_uploads` task takes a Redis lock (`backend/app/workers/tasks.py:1236`) so running it manually while the scheduled run is in flight is safe.

---

## 7. Monitoring quick reference

| Surface | What it covers | First place to look for… |
|---|---|---|
| **Sentry** | Backend + worker exceptions, transaction perf | Crashed handlers, slow endpoints, regression after deploy |
| **Grafana Cloud** (if `GRAFANA_*` set) | Infra metrics — CPU, RAM, disk, Postgres conns | Resource exhaustion, vacuum behaviour, slow queries |
| **Better Stack** | External uptime + status page | "Is the site actually reachable from outside our network?" |
| **Application logs** | `dcp logs -f backend worker beat` | Anything that didn't make it to Sentry (warnings, log lines) |
| **Postgres slow queries** | `pg_stat_statements` (enabled) | Missing index candidates, n+1 patterns |
| **Prometheus** | API `GET /metrics`; worker `worker:9100/metrics` (multiprocess, in-network only) | LLM latency/errors, prompt-cache hit rate, RAG: `rag_retrieval_duration_seconds`, `rag_retrievals_total{outcome="empty"}`, `rag_rerank_total{outcome="fallback"}`, `rag_embedding_failures_total`, `rag_answers_total{cited}`, `rag_helper_tokens_total`; images: `image_generations_total`; Deep Research: `research_runs_total{depth,outcome}`, `research_duration_seconds`, `research_pages_total{outcome}` |
| **Redis state** | `INFO memory`, `INFO clients`, `LLEN celery` | Broker saturation, connection leaks |

Logs follow structured JSON to stdout; forward to Loki / CloudWatch in production (see DEPLOY.md §5).

---

## 8. Escalation

**Page on-call immediately (wake somebody up):**

- Total app down > 5 minutes (status page red, `/api/health` fails).
- Stripe payments are failing or charging twice — financial impact.
- Suspected data corruption (any row count loss, unexpected DROPs, schema drift between replicas).
- Active security incident (suspected breach, leaked credential, ongoing attack).
- Postgres or `redis-broker` won't start and restart loop persists past 3 attempts.

**Handle next morning:**

- A single non-critical service degraded but main flow works (e.g. KB recall slow but agents still answer).
- Sentry rate of routine errors elevated but no user-facing impact.
- Backup sidecar skipped a single run.
- Slow Stripe webhook deliveries that are still eventually succeeding.

When you do page, lead with: blast radius, current state, what's been tried, what you need.

---

## 9. Useful diagnostic queries

Drop these into a saved snippet — every one is hit at least once a month.

```sql
-- Runs currently in flight
SELECT id, agent_id, user_id, started_at, status
FROM runs
WHERE status = 'running'
ORDER BY started_at;

-- Top 10 users by runs in the last 24h (abuse / cost watch)
SELECT user_id, COUNT(*) AS runs
FROM runs
WHERE started_at > NOW() - INTERVAL '24 hours'
GROUP BY user_id
ORDER BY runs DESC
LIMIT 10;

-- Users near zero credits (proactive support)
SELECT email, credits
FROM users
WHERE credits < 50 AND is_active;

-- Recent admin actions (audit trail)
SELECT *
FROM admin_audit_logs
ORDER BY created_at DESC
LIMIT 50;

-- Failed runs by error class, last 7d
SELECT error_type, COUNT(*) AS n
FROM runs
WHERE status = 'failed' AND created_at > NOW() - INTERVAL '7 days'
GROUP BY error_type
ORDER BY n DESC;

-- Webhook deliveries that haven't reconciled
SELECT event_id, attempts, last_error
FROM stripe_webhook_events
WHERE status != 'processed' AND created_at > NOW() - INTERVAL '24 hours'
ORDER BY created_at DESC;
```

Wrap any heavy analytical query in `EXPLAIN (ANALYZE, BUFFERS)` before running it on prod during peak hours.

---

## 10. Backup verification (quarterly drill)

Untested backups are not backups. Once per quarter:

1. Spin up a staging-equivalent VPS (same Docker compose, empty volumes, dummy `.env`).
2. Copy the most recent `agentforge-*.sql.gz` from prod's `postgres_backups` volume (or S3 mirror).
3. Restore using procedure 4.1.
4. Boot the stack; run `dcp exec backend alembic current` to confirm schema matches.
5. Log in as a known test user; confirm dashboards, agents, knowledge base recall, and a fresh agent run all work.
6. Record the restore time — that's the actual RTO. Update PRODUCTION_AUDIT if it drifts.
7. Tear the staging host down.

If any step fails, that's a P1 — the backup pipeline is broken even if files are landing on disk.

---

## Appendix: file-touchpoint index

- Compose base: [`docker-compose.yml`](../../docker-compose.yml)
- Production overlay: [`docker-compose.prod.yml`](../../docker-compose.prod.yml)
- Reverse proxy: [`infra/Caddyfile`](../../infra/Caddyfile)
- Postgres backup sidecar: [`infra/postgres-backup/backup.sh`](../../infra/postgres-backup/backup.sh)
- Celery beat schedule: [`backend/app/workers/celery_app.py:60`](../../backend/app/workers/celery_app.py)
- Orphan upload cleanup task: [`backend/app/workers/tasks.py:1218`](../../backend/app/workers/tasks.py)
- KB recall partial-failure log line: [`backend/app/core/engine.py:280`](../../backend/app/core/engine.py)
- Admin lifecycle endpoints: [`backend/app/api/admin/ai_models.py:243`](../../backend/app/api/admin/ai_models.py)
