# Deployment guide

> See PRODUCTION_AUDIT.md for the full audit. This file covers the day-to-day
> operations: first deploy, rolling updates, rollback, troubleshooting.

## 0. One-time setup

1. Copy `.env.example` to `.env`, set every required key (especially
   `JWT_SECRET_KEY`, `POSTGRES_PASSWORD`, `REDIS_PASSWORD`, `APP_DOMAIN`,
   `LETSENCRYPT_EMAIL`).
   ```bash
   cp .env.example .env
   chmod 600 .env
   $EDITOR .env
   ```
2. **Production secrets**: replace `env_file: .env` with Docker secrets
   (template at the bottom of `docker-compose.prod.yml`) or wire up an
   external secret store. **Never commit a real `.env`.**
3. First TLS issuance — point DNS at the server, leave `ACME_CA=` empty in
   `.env`, and Caddy will request a Let's Encrypt cert on startup. Use
   `ACME_CA="acme_ca https://acme-staging-v02.api.letsencrypt.org/directory"`
   while testing to avoid hitting LE rate limits.

## 1. First deploy

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml build
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

Backend's entrypoint runs `alembic upgrade head` under a Postgres advisory
lock before starting uvicorn — so it's safe even with multiple backend
replicas. Worker and beat services have `AUTO_MIGRATE=0` set so they skip
the migration step.

Verify:

```bash
docker compose ps                                 # all services healthy
curl -fsSI https://${APP_DOMAIN}/api/health       # 200 OK
docker compose exec postgres-backup ls /backups   # backup volume mounted
```

## 2. Rolling update (zero/near-zero downtime)

The single-host Compose stack does NOT support true zero-downtime rolling
deploys without an orchestrator (Kubernetes, Nomad). For single-host use:

```bash
# 1. Pull latest code
git pull --ff-only origin main

# 2. Rebuild only changed images
docker compose -f docker-compose.yml -f docker-compose.prod.yml build backend frontend worker beat

# 3. Apply DB migrations through a one-shot container (advisory-locked)
docker compose -f docker-compose.yml -f docker-compose.prod.yml run --rm backend alembic upgrade head

# 4. Recreate services. Caddy stays up; backend+frontend cycle in ~5s each.
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d backend frontend worker beat

# 5. Wait for healthy
watch docker compose ps
```

The `restart: unless-stopped` policy + Caddy healthcheck routing means brief
backend/frontend restarts surface as 502s for a few seconds. To eliminate
even that window, scale backend to 2 replicas (`docker compose up -d
--scale backend=2`) before recreate; Caddy load-balances and the recreate
cycles one at a time.

For true zero-downtime, migrate to Kubernetes with rolling updates or run
two Compose stacks behind a load balancer (blue/green).

## 3. Rollback

If a deploy is bad:

```bash
# 1. Revert code
git revert <bad-sha>           # or: git reset --hard <previous-good-sha>

# 2. Rebuild + restart
docker compose -f docker-compose.yml -f docker-compose.prod.yml build
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d

# 3. If a migration needs reverting, run a one-shot:
docker compose -f docker-compose.yml -f docker-compose.prod.yml run --rm backend alembic downgrade -1
```

⚠️ Some migrations have no clean downgrade (data transforms, encryption).
Always test downgrade paths before pushing irreversible migrations to prod.
The encryption migration (`p1l2t3w4h5s6`) destroys plaintext webhook
secrets on upgrade — restore from backup if you need to roll back past it.

## 4. Backups

`postgres-backup` runs `pg_dump` daily at 02:30 UTC into the
`postgres_backups` volume. Retention is `BACKUP_RETAIN_DAYS` (default 7).
Optionally also uploads to `s3://$AWS_BACKUP_BUCKET`.

Restore:

```bash
# From local volume
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec postgres-backup \
    ls -lh /backups
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T postgres \
    psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" < <(
        docker compose exec postgres-backup gunzip -c /backups/agentforge-YYYYMMDDTHHMMSSZ.sql.gz
    )
```

Test restore at least once per quarter — untested backups are not backups.

## 5. Observability

Set `SENTRY_DSN` in `.env` to enable error reporting (Sentry SDK is wired
into both FastAPI and Celery via `init_sentry`). Adjust
`SENTRY_TRACES_SAMPLE_RATE` to control performance tracing volume.

Logs are emitted as JSON to stdout (Docker collects them). For production,
forward to a centralized log store (Loki, CloudWatch, etc.).

## 6. Common issues

| Symptom | Cause | Fix |
|---|---|---|
| Backend stuck on "starting" | First migration on huge table | Wait — entrypoint advisory-locks the migration; watch logs |
| 502 from Caddy after deploy | Backend not healthy yet | Wait ~10s; check `docker compose logs backend` |
| TLS cert request fails | DNS not propagated, or LE rate limit | Verify `APP_DOMAIN` resolves to host; use `ACME_CA` staging |
| Workers stop picking up new tasks | Broker lost (AOF disabled?) | Check `redis_broker_data` volume mounted + `--appendonly yes` |
| Migrations stuck behind a peer | Multi-replica rolling upgrade race | Expected — peer holds advisory lock, second container waits then exits |
