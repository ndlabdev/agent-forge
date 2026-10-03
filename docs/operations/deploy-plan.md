# Production Deploy Plan

End-to-end plan for the **first** production deploy of AgentForge to a
single Hetzner VPS, going from "code on laptop" to "https://your-domain
is live with monitoring + backups". This is a one-time runbook; for
day-2 ops see [runbook.md](runbook.md).

> Target: **2-3 hours of focused work** assuming accounts already signed up.
> Total monthly cost after deploy: **~$8/mo + LLM usage**.

## Pre-deploy checklist

Do these BEFORE starting Phase 1 — most can be done a day in advance.

### Accounts to create (15 min each)

| Service | URL | Purpose | Free tier |
|---|---|---|---|
| **Hetzner Cloud** | hetzner.com/cloud | VPS hosting | – ($7/mo) |
| **Cloudflare** | dash.cloudflare.com | Domain + DNS + R2 storage + DDoS | ✅ |
| **Anthropic** | console.anthropic.com | LLM API (required) | – ($5 minimum top-up) |
| **Google AI Studio** | aistudio.google.com | LLM API (optional, free) | ✅ 1M token/day Gemini Flash |
| **Resend** | resend.com | Transactional email | ✅ 3k/mo |
| **Sentry** | sentry.io | Error tracking | ✅ 5k events/mo |
| **Better Stack** | betterstack.com | Uptime monitor + status page | ✅ 10 monitors |
| **Grafana Cloud** (optional) | grafana.com/cloud | Metrics + logs | ✅ 10k series |

### Domain (one-time, ~15 min)

- [ ] Buy domain at Cloudflare Registrar ($9.77/yr `.com`) or transfer existing
- [ ] Confirm DNS is managed by Cloudflare (not registrar's default DNS)
- [ ] Have an **admin email** ready that you control (`ops@your-domain.com` or personal)

### Local prep (10 min)

- [ ] Push current AgentForge code to a Git repo (GitHub/GitLab) you can clone on VPS
- [ ] Verify `.env.example` has every var you need — it does, but skim to confirm
- [ ] Generate secrets locally (don't reuse):
  ```bash
  echo "SECRET_KEY=$(openssl rand -hex 32)"
  echo "JWT_SECRET_KEY=$(openssl rand -hex 32)"
  echo "POSTGRES_PASSWORD=$(openssl rand -base64 32 | tr -d '/+=')"
  echo "REDIS_PASSWORD=$(openssl rand -base64 32 | tr -d '/+=')"
  ```
- [ ] Save them in a password manager (1Password / Bitwarden). You will not commit `.env` to Git.

### Anthropic API key

- [ ] Add $5 credit to Anthropic account
- [ ] Create API key, save in password manager

### Optional: pre-warm other services
- [ ] Google AI Studio: create API key (free tier ready)
- [ ] Resend: create API key, verify a sending domain (or use Resend's default for showcase)
- [ ] Sentry: create FastAPI project, copy DSN
- [ ] Cloudflare R2: create bucket `agentforge-prod`, generate R2 API token (Object Read + Write)
- [ ] R2 CORS: allow `GET` from the app origin (the UI fetches run files — generated images, audio — through the 307 to a presigned URL)
- [ ] Better Stack: prepare 2 monitors (`https://your-domain` and `https://your-domain/api/health`)
- [ ] Stripe (if billing): create products, copy `STRIPE_*` keys

---

## Phase 1 — Provision VPS (15 min)

### 1.1 Create Hetzner VPS

- [ ] Login → Cloud → Servers → Create
- [ ] Location: **Falkenstein** (EU) or **Ashburn** (US) closest to majority users
- [ ] Image: **Ubuntu 24.04 LTS**
- [ ] Type: **CAX21** (ARM, €6.49/mo, 4 vCPU/8GB/80GB) — comfortable for the full 13-container stack
  - If unsure about ARM compat: pick **CPX31** (€10.59/mo, x86 4vCPU/8GB/160GB) instead
- [ ] Networking: IPv4 + IPv6, default firewall off (we'll use `ufw` on the VM)
- [ ] **SSH key**: paste your laptop's `~/.ssh/id_ed25519.pub`. Do NOT set a root password.
- [ ] Name: `agentforge-prod`
- [ ] Create — wait ~30s for IP to appear

### 1.2 First login

```bash
ssh root@<VPS_IP>
```

If you see the welcome banner, Phase 1 done.

---

## Phase 2 — Harden VPS (30 min)

Don't skip these — a hardened VPS is the difference between "showcase
project" and "got pwned in 24h via SSH brute force".

### 2.1 Create deploy user

```bash
# As root on the VPS
adduser --disabled-password --gecos "" deploy
usermod -aG sudo deploy

# Copy your SSH key from root → deploy
mkdir -p /home/deploy/.ssh
cp ~/.ssh/authorized_keys /home/deploy/.ssh/
chown -R deploy:deploy /home/deploy/.ssh
chmod 700 /home/deploy/.ssh
chmod 600 /home/deploy/.ssh/authorized_keys

# Confirm deploy user can sudo without password
echo "deploy ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/deploy
```

### 2.2 Lock down SSH

```bash
# Edit /etc/ssh/sshd_config
sed -i 's/^#*PermitRootLogin.*/PermitRootLogin no/' /etc/ssh/sshd_config
sed -i 's/^#*PasswordAuthentication.*/PasswordAuthentication no/' /etc/ssh/sshd_config
sed -i 's/^#*PubkeyAuthentication.*/PubkeyAuthentication yes/' /etc/ssh/sshd_config

systemctl restart sshd

# IMPORTANT: test login from a SECOND terminal BEFORE closing this one
# ssh deploy@<VPS_IP>  ← must succeed
```

If the second terminal fails to log in, fix sshd_config from the original
session. Don't proceed until `deploy` can SSH.

### 2.3 Firewall

```bash
ufw allow 22/tcp comment 'ssh'
ufw allow 80/tcp comment 'http (caddy redirect to https)'
ufw allow 443/tcp comment 'https'
ufw default deny incoming
ufw default allow outgoing
ufw --force enable
ufw status
```

### 2.4 Fail2ban for SSH brute-force

```bash
apt update
apt install -y fail2ban
systemctl enable --now fail2ban
fail2ban-client status sshd
```

### 2.5 Auto security updates

```bash
apt install -y unattended-upgrades
dpkg-reconfigure -plow unattended-upgrades   # answer "Yes"
```

### 2.6 Install Docker

```bash
# Switch to deploy user from here on
su - deploy
sudo apt install -y curl
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker deploy

# Logout + login to apply group
exit
ssh deploy@<VPS_IP>

docker --version           # should print 27.x or newer
docker compose version     # should print 2.x
```

---

## Phase 3 — DNS + Cloudflare (15 min)

### 3.1 Point domain to VPS

In Cloudflare DNS:
- [ ] Add **A** record: `@` → `<VPS_IPv4>`, **Proxy ON** (orange cloud)
- [ ] Add **AAAA** record: `@` → `<VPS_IPv6>`, **Proxy ON**
- [ ] Add **CNAME** `www` → `@`, **Proxy ON**

### 3.2 SSL/TLS mode

- [ ] Cloudflare → SSL/TLS → **Full (strict)** — required for Let's Encrypt + Cloudflare proxy to coexist
- [ ] Edge Certificates → **Always Use HTTPS = On**
- [ ] Edge Certificates → **HSTS = On** (max-age 12 months)

### 3.3 Wait for DNS propagation

```bash
# On laptop
dig +short your-domain.com
# Should print the Cloudflare IP (not your VPS IP — that's normal, proxy is ON)

# Direct check via VPS IP
curl -I http://<VPS_IPv4>
# Connection refused is fine for now — Caddy isn't running yet
```

---

## Phase 4 — Deploy app (30 min)

### 4.1 Clone repo

```bash
# On VPS as deploy
cd ~
git clone https://github.com/<your>/agentforge.git
cd agentforge
```

### 4.2 Create `.env`

```bash
cp .env.example .env
chmod 600 .env
nano .env    # or vim
```

Fill in **every** required value. Reference table:

| Var | Value | Source |
|---|---|---|
| `APP_ENV` | `production` | – |
| `DEBUG` | `false` | – |
| `ALLOWED_ORIGINS` | `https://your-domain.com` | – |
| `FRONTEND_URL` | `https://your-domain.com` | – |
| `APP_DOMAIN` | `your-domain.com` | Caddy uses this for cert |
| `LETSENCRYPT_EMAIL` | `ops@your-domain.com` | LE renewal alerts |
| `ACME_CA` | *empty* | Empty = LE production |
| `SECRET_KEY` | from password manager | – |
| `JWT_SECRET_KEY` | from password manager | – |
| `POSTGRES_USER` | `agentforge` | – |
| `POSTGRES_PASSWORD` | from password manager | – |
| `POSTGRES_DB` | `agentforge` | – |
| `DATABASE_URL` | `postgresql+asyncpg://agentforge:${POSTGRES_PASSWORD}@pgbouncer:5432/agentforge` | Through pgbouncer |
| `PGBOUNCER_ENABLED` | `true` | Tells app to use NullPool |
| `REDIS_PASSWORD` | from password manager | – |
| `REDIS_URL` | `redis://:${REDIS_PASSWORD}@redis-cache:6379/0` | – |
| `REDIS_BROKER_URL` | `redis://:${REDIS_PASSWORD}@redis-broker:6379/0` | – |
| `REDIS_PUBSUB_URL` | `redis://:${REDIS_PASSWORD}@redis-pubsub:6379/0` | – |
| `ANTHROPIC_API_KEY` | `sk-ant-...` | Anthropic console |
| `GOOGLE_API_KEY` | `AIza...` | Google AI Studio |
| `RESEND_API_KEY` | `re_...` | Resend dashboard |
| `ADMIN_NOTIFICATION_EMAIL` | your email | Model lifecycle + alerts |
| `SENTRY_DSN` | `https://...@...ingest.sentry.io/...` | Sentry project |
| `STORAGE_BACKEND` | `s3` | – |
| `S3_BUCKET` | `agentforge-prod` | R2 bucket |
| `S3_ENDPOINT_URL` | `https://<account-id>.r2.cloudflarestorage.com` | R2 docs |
| `S3_ACCESS_KEY_ID` | R2 token id | – |
| `S3_SECRET_ACCESS_KEY` | R2 token secret | – |
| `S3_REGION` | `auto` | R2 convention |
| `AWS_BACKUP_BUCKET` | `agentforge-prod` (or separate) | Same R2 |
| `AWS_ACCESS_KEY_ID` | R2 token id | – |
| `AWS_SECRET_ACCESS_KEY` | R2 token secret | – |
| `AWS_S3_ENDPOINT_URL` | `https://<account-id>.r2.cloudflarestorage.com` | – |
| `AWS_DEFAULT_REGION` | `auto` | – |
| `STRIPE_SECRET_KEY` | `sk_live_...` | Optional |
| `STRIPE_WEBHOOK_SECRET` | `whsec_...` | After webhook created |
| `STRIPE_PRO_PRICE_ID` | `price_...` | Stripe Dashboard |
| `STRIPE_BUSINESS_PRICE_ID` | `price_...` | – |
| `GOOGLE_CLIENT_ID` / `_SECRET` | from Google Cloud Console | Optional |
| `GITHUB_CLIENT_ID` / `_SECRET` | from GitHub Developer Settings | Optional |

Verify no typos:
```bash
# Sanity check that vars referenced inline expand correctly
grep -E "^\w+=" .env | grep -v '^#' | wc -l   # ~40+ non-empty lines expected
```

### 4.3 Build + start

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml build
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

First build: ~5-10 minutes (downloads + builds 5 images).

### 4.4 Watch services come up

```bash
watch docker compose ps
# Hit Ctrl+C when all 13 services show "Up X (healthy)"
```

Expected: backend, worker, beat, postgres, pgbouncer, redis-cache, redis-broker, redis-pubsub, frontend, caddy, postgres-backup — all healthy.

If anything stuck at `(health: starting)` after 2 min, check logs:
```bash
docker compose logs <service-name> --tail 50
```

### 4.5 Verify migration ran

```bash
docker compose exec backend alembic current
# Should print latest revision id (e.g., e1v2e3n4t5l6)
```

---

## Phase 5 — TLS + first verify (15 min)

### 5.1 Wait for Let's Encrypt cert

Caddy auto-issues on first request to `https://your-domain.com`. First request takes 10-30s while LE issues. Hit it from laptop:

```bash
curl -I https://your-domain.com
# Expect HTTP/2 200 — confirms Caddy + LE cert + frontend reachable

curl https://your-domain.com/api/health
# Expect {"status":"ok"} — confirms backend reachable through Caddy
```

### 5.2 Verify HSTS + headers

```bash
curl -sI https://your-domain.com | grep -iE "strict-transport|x-content|referrer"
# Expect: strict-transport-security, x-content-type-options, referrer-policy
```

### 5.3 Open in browser

- [ ] Open `https://your-domain.com` in incognito
- [ ] Should see frontend home page
- [ ] Padlock icon green (valid cert)
- [ ] No mixed content warnings

---

## Phase 6 — Bootstrap first admin (5 min)

### 6.1 Sign up first user

- [ ] In browser: `https://your-domain.com/signup`
- [ ] Enter email + password → submit
- [ ] Check email for verification link (Resend should deliver)
- [ ] Click verify

### 6.2 Promote to admin via SQL

```bash
docker compose exec postgres psql -U agentforge -d agentforge \
  -c "UPDATE users SET is_admin=true WHERE email='you@email.com';"
# UPDATE 1
```

### 6.3 Verify admin access

- [ ] Refresh browser
- [ ] Navigate to `/admin` — admin panel loads
- [ ] Check `/admin/users` — your user appears

---

## Phase 7 — External services wiring (1 hour)

### 7.1 Sentry verification

Trigger an intentional error:
```bash
curl https://your-domain.com/api/v1/this-does-not-exist
```
Within 60s, Sentry dashboard should show a new issue.

### 7.2 Resend domain verification (production-grade)

- [ ] Resend dashboard → Domains → Add `your-domain.com`
- [ ] Add DNS records Resend gives you (SPF, DKIM, DMARC) to Cloudflare DNS
- [ ] Wait ~10 min for verification
- [ ] Without this, emails will go to spam

### 7.3 Stripe webhook (if billing enabled)

- [ ] Stripe Dashboard → Developers → Webhooks → Add endpoint
- [ ] URL: `https://your-domain.com/api/v1/billing/webhook`
- [ ] Events: `checkout.session.completed`, `customer.subscription.created`, `customer.subscription.updated`, `customer.subscription.deleted`, `invoice.payment_succeeded`, `invoice.payment_failed`
- [ ] Copy "Signing secret" → put in `.env` as `STRIPE_WEBHOOK_SECRET`
- [ ] Restart backend: `docker compose restart backend`
- [ ] Test: Stripe → Webhooks → Send test event → expect 200 OK in delivery log

### 7.4 Better Stack uptime monitor

- [ ] Add monitor: `https://your-domain.com` (HTTP 200, every 3 min)
- [ ] Add monitor: `https://your-domain.com/api/health` (HTTP 200)
- [ ] Notification channel: email/Slack
- [ ] Public status page: enable, copy URL for landing page footer

### 7.5 OAuth providers (if enabling)

**Google OAuth**:
- [ ] Google Cloud Console → APIs & Services → OAuth consent screen → Configure
- [ ] Credentials → Create OAuth client ID → Web application
- [ ] Authorized redirect URI: `https://your-domain.com/auth/google/callback`
- [ ] Save Client ID + Secret in `.env`
- [ ] Restart backend

**GitHub OAuth**:
- [ ] GitHub → Settings → Developer settings → OAuth Apps → New
- [ ] Callback URL: `https://your-domain.com/auth/github/callback`
- [ ] Save Client ID + Secret in `.env`
- [ ] Restart backend

---

## Phase 8 — Smoke tests (30 min)

Run through the critical paths end-to-end. If any fail, do NOT consider production launched.

### 8.1 Auth smoke

- [ ] Sign up new test user via UI
- [ ] Receive verification email (check inbox + Resend logs)
- [ ] Verify, login
- [ ] Logout, login again
- [ ] Forgot password → reset link → reset → login with new password

### 8.2 Agent smoke

- [ ] Create agent (system prompt + select Gemini Flash + no tools)
- [ ] Run agent with task "Hello, what model are you?"
- [ ] Verify WebSocket streams text in real time
- [ ] Verify Sentry has no new issues
- [ ] Verify credit deducted (check Profile/Billing)

### 8.3 Chat smoke

- [ ] Create chat session
- [ ] Send text message → assistant replies (streaming visible)
- [ ] Upload image + send "describe this" → assistant describes (verify [features/chat.md](../docs/features/chat.md) for image flow)

### 8.4 KB smoke

- [ ] Create knowledge base
- [ ] Upload a PDF
- [ ] Wait for status=ready (check `/admin/knowledge-bases` if slow)
- [ ] Attach KB to agent
- [ ] Run agent with question about PDF content
- [ ] Verify response cites PDF (or at least references the content)

### 8.5 Backup smoke

```bash
# Force a Postgres backup now
docker compose exec postgres-backup /usr/local/bin/backup.sh

# Verify backup file created
docker volume inspect agentforge_postgres_backups
docker run --rm -v agentforge_postgres_backups:/data alpine ls -lh /data

# If R2 configured, verify upload
# Cloudflare R2 dashboard → bucket → see file
```

### 8.6 Lifecycle smoke

```bash
# Trigger model health check
docker compose exec backend python -c "
import asyncio
from app.workers.model_lifecycle import _run_health_check
print(asyncio.run(_run_health_check()))
"
# Should print {'deprecated': 0} (assuming all current models still active)
```

---

## Phase 9 — Lock down (15 min)

### 9.1 Final security pass

- [ ] `ls -la /home/deploy/agentforge/.env` — mode `-rw-------` (600), owner deploy
- [ ] `docker compose ps` — confirm 13 services healthy, none exposed on host except Caddy 80/443
- [ ] `ufw status` — only 22/80/443 open
- [ ] `fail2ban-client status sshd` — active
- [ ] `unattended-upgrades --dry-run --debug | tail` — would-install list looks reasonable

### 9.2 Schedule first backup verification

Add to calendar: in **30 days**, restore the most recent Postgres backup
to a throwaway VPS and verify it works. Backups you've never tested
restoring don't count as backups.

### 9.3 Set up alert subscriptions

- [ ] Sentry → Project → Alerts → email me on new issue
- [ ] Better Stack → notification rules → email + Slack on downtime
- [ ] Cloudflare → Notifications → enable DDoS attack alerts

### 9.4 Update DNS TTLs to 1 hour

Cloudflare → DNS records → set TTL of `@` and `www` to **Auto** (Cloudflare proxy makes this moot, but consistency).

---

## Rollback plan

If something goes wrong post-deploy and you need to revert:

### Application bug → roll back code

```bash
cd ~/agentforge
git log --oneline -10                # find last-known-good commit
git checkout <good-commit>
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

### Bad migration → restore Postgres backup

```bash
# 1. Stop backend + worker so no new writes
docker compose stop backend worker beat

# 2. Restore from backup
docker run --rm -v agentforge_postgres_backups:/backups alpine ls /backups
# Pick most recent backup

gunzip -c /var/lib/docker/volumes/agentforge_postgres_backups/_data/agentforge-YYYYMMDDTHHMMSSZ.sql.gz \
  | docker compose exec -T postgres psql -U agentforge agentforge

# 3. Restart
docker compose start backend worker beat
```

### Everything broken → nuke VPS, re-deploy

```bash
# On Hetzner: delete server (snapshots saved if you took one)
# Provision fresh VPS, re-run this entire plan
# Restore Postgres (includes RAG vectors) from R2 backup
```

Provisioning fresh is faster than debugging when in doubt.

---

## Cost summary

### One-time

| Item | Cost |
|---|---|
| Domain `.com` (year 1) | $10 |
| Anthropic API top-up | $5-10 |
| OpenAI top-up (if used) | $5 |
| **Total month 1** | **~$20-25** |

### Recurring monthly

| Item | Cost |
|---|---|
| Hetzner CAX21 ARM (4 vCPU / 8GB) | $7 |
| Domain amortized | $0.85 |
| Cloudflare R2 (<10GB free) | $0 |
| Cloudflare DNS + proxy | $0 |
| Let's Encrypt | $0 |
| Resend (free 3k/mo) | $0 |
| Sentry (free 5k errors/mo) | $0 |
| Better Stack (free 10 monitors) | $0 |
| Grafana Cloud (free 10k series) | $0 |
| OAuth Google/GitHub | $0 |
| Stripe (no monthly fee) | $0 (2.9%+30¢/tx variable) |
| LLM API (Anthropic + Gemini) | $5-50 typical |
| **Total recurring** | **~$13-58/mo** |

For pure showcase (no real users, recruiter only): **~$8/mo + ~$5 LLM credit lasting months**.

---

## Maintenance schedule going forward

Use [runbook.md](runbook.md) for the recurring checks. Summary:

| Cadence | What |
|---|---|
| **Daily (5 min)** | `docker compose ps`, Sentry inbox, Better Stack uptime |
| **Weekly (15 min)** | Backup verification, lifecycle events, image updates |
| **Monthly (30 min)** | Cost review, model catalog review, dependency updates |
| **Quarterly** | Backup RESTORE drill, security patch audit, password rotation |
| **Yearly** | Domain renewal (auto), Anthropic top-up (when needed) |

---

## What to do AFTER deploy succeeds

1. **Tell first recruiter / user** — soft launch
2. **Watch Sentry for 48h** — catch issues real users find
3. **Tune** — if metrics suggest, bump worker concurrency or VPS size
4. **Write a launch post** — link to https://your-domain.com on LinkedIn / Twitter / portfolio
5. **Schedule the first quarterly review** in your calendar now

---

## Common deploy-time gotchas

| Symptom | Cause | Fix |
|---|---|---|
| Caddy fails to get LE cert | DNS not propagated yet | Wait 5-10 min, restart caddy |
| Cert error "challenge failed" | Cloudflare proxy ON before LE issues | Temporarily set proxy OFF, then back ON after cert |
| Backend health check fails | Postgres password mismatch | Verify `.env` `POSTGRES_PASSWORD` matches across all DB-touching vars |
| Worker not registered tasks | `include=[...]` in celery_app.py missing module | Check logs `docker compose logs worker --tail 50` |
| Migration error on first deploy | Old migration state somehow | `alembic upgrade head` manually; check `alembic_version` table |
| Email not delivered | Resend domain unverified | Verify domain in Resend dashboard, add SPF/DKIM |
| OAuth callback "redirect_uri_mismatch" | Wrong callback URL in provider console | Confirm exact match: `https://your-domain.com/auth/google/callback` |
| Storage upload fails | R2 token wrong scope | Re-issue R2 token with Object Read + Write for the specific bucket |
| Stripe webhook signature mismatch | Wrong `STRIPE_WEBHOOK_SECRET` | Copy fresh from Stripe Dashboard → Webhooks → Signing secret |

---

## Quick reference — useful one-liners post-deploy

```bash
# Container status
docker compose ps

# Live logs (all services)
docker compose logs -f --tail 100

# Restart a single service
docker compose restart backend

# Pull latest code + rebuild
cd ~/agentforge && git pull && \
  docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build

# Apply migration manually
docker compose exec backend alembic upgrade head

# Promote user to admin
docker compose exec postgres psql -U agentforge -c \
  "UPDATE users SET is_admin=true WHERE email='you@email.com'"

# Force backup now
docker compose exec postgres-backup /usr/local/bin/backup.sh

# Check Redis queue depth
docker compose exec redis-broker redis-cli -a $REDIS_PASSWORD --no-auth-warning llen celery

# Tail Caddy access log
docker compose logs caddy --tail 100 -f
```

---

## Sign-off checklist

Before declaring deploy "done":

- [ ] HTTPS works, cert valid 90+ days
- [ ] All 13 containers `(healthy)`
- [ ] Migration at latest revision
- [ ] First admin user promoted
- [ ] Sentry receiving events
- [ ] Backup ran at least once and file exists
- [ ] Better Stack monitors green
- [ ] Smoke tests all passed
- [ ] `.env` chmod 600
- [ ] Password manager has all secrets
- [ ] You took a fresh VPS snapshot via Hetzner UI (insurance for any catastrophic mistake)

You're done. Welcome to production.
