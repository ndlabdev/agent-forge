---
name: security
description: Security hardening, authentication, encryption, Docker security, server setup, and performance optimization for AgentForge. Use when implementing auth, encryption, rate limiting, caching, Docker config, or server deployment.
---

# AgentForge — Security & Performance

## Authentication

### JWT Tokens
- Access Token: 15 min expiry, returned in response body (used in `Authorization: Bearer` header)
- Refresh Token: 7 days expiry, rotated after every use
- Both created via `create_access_token()` / `create_refresh_token()` in `app/utils/security.py`

### Refresh Token Security (Implemented)
- Refresh token stored as **HttpOnly + Secure + SameSite=Strict cookie** (XSS-safe)
- Token hash `SHA256(refresh_token)` stored in Redis with key `rt:{user_id}`, TTL 7 days
- Rotation: every `/auth/refresh` call issues new token + invalidates old one
- Token reuse detection: hash mismatch → revoke all tokens for user → 401
- Endpoint accepts both cookie (web) and body `refresh_token` (mobile/API clients)

### Two-Factor Authentication (2FA / TOTP)
- TOTP via `pyotp` library, QR code via `qrcode[pil]`
- TOTP secret encrypted with AES-256-GCM at rest (`encrypt_api_key` / `decrypt_api_key`)
- Backup codes: 10 codes, `secrets.token_hex(8)` (64-bit entropy), SHA-256 hashed, stored as JSONB
- Backup code verification: `hmac.compare_digest` with full scan (no early return) — timing-safe
- 2FA session: JWT with `type: "2fa_session"` + unique `jti`, 5-min TTL, hash stored in Redis (`2fa:{user_id}`)
- Atomic verify-and-revoke via Redis `GETDEL` — prevents session token reuse race condition
- `last_login_at` only updated after successful 2FA verification (not at password step)
- 2FA enforced on both email/password login AND OAuth (Google/GitHub) callbacks
- QR generation offloaded to thread (`asyncio.to_thread`) to avoid blocking event loop
- Endpoints: `/auth/2fa/setup`, `/auth/2fa/confirm`, `/auth/2fa/disable`, `/auth/2fa/backup-codes`, `/auth/2fa/verify`, `/auth/2fa/verify-backup`
- Shared token issuance via `app/api/v1/_auth_helpers.py` (`issue_tokens`, `set_refresh_cookie`)

### Password Hashing
- bcrypt 12 rounds via `bcrypt` library directly (NOT passlib — incompatible with bcrypt >= 4.x)
- `hash_password()` / `verify_password()` in `app/utils/security.py`

### Rate Limiting
- Login: 5 attempts / 15 min / IP
- Register: 3 accounts / hour / IP
- 2FA verify: 5 attempts / 15 min / IP
- 2FA setup: 5 attempts / hour / user
- Run creation: 10 / min / user_id
- WebSocket connections: 20 / min / user_id
- Implementation: atomic Lua script `INCR + EXPIRE` in Redis (no race conditions)
- Real client IP from `X-Forwarded-For` header (nginx proxy-aware)

## Input Validation
- All request bodies validated via Pydantic schemas
- Agent `system_prompt`: max 50,000 chars
- Agent `description`: max 5,000 chars
- Run `task`: max 10,000 chars

## API Security
- CORS: origins configured via `ALLOWED_ORIGINS` env var (no wildcard in production)
- Security headers on all responses (via `_SecurityHeadersMiddleware` in `app/__init__.py`):
  - `X-Frame-Options: DENY`
  - `X-Content-Type-Options: nosniff`
  - `X-XSS-Protection: 1; mode=block`
  - `Referrer-Policy: strict-origin-when-cross-origin`
- Swagger docs (`/docs`) hidden in production (`DEBUG=false`)
- SQLAlchemy ORM only — no raw SQL
- SSRF protection on `web_scrape` and `http_request` tools (private IP blocklist via `app/tools/_ssrf.py`)

## Encryption
- Transit: TLS 1.3 (HTTPS everywhere in production)
- BYOK API keys: AES-256-GCM before database storage (model exists: `user_api_keys`)
- TOTP secrets: AES-256-GCM before database storage (reuses `encrypt_api_key` / `decrypt_api_key`)
- Secrets: `.env` only, no hardcoded values, no defaults for sensitive fields
- Stripe webhook: signature verification via `stripe.Webhook.construct_event()`

## Stripe Payment Security
- Checkout sessions created server-side only (secret key never exposed to frontend)
- Webhook signature verification prevents spoofed events
- Idempotency guard: `CreditTransaction.reference_id` (unique) prevents double-crediting
- Atomic credit addition: `UPDATE users SET credits = credits + amount WHERE id = user_id`

## Docker Security
- Non-root user (appuser)
- Read-only filesystem + tmpfs /tmp
- CPU/memory limits
- `no-new-privileges`

## Server (Production VPS)
- SSH key only, custom port, disable root login
- UFW firewall (80, 443, SSH only)
- Fail2ban
- Auto security updates

## Performance

### Database
- Connection pool: `pool_size=10`, `max_overflow=20`, `pool_pre_ping=True`
- Indexes on all FKs and frequent WHERE/ORDER BY columns
- Cursor-based pagination (never offset, except `/billing/transactions`)

### Redis Caching
- LLM responses: TTL 1 hour (key = SHA256 of model+system+messages+tools)
- Refresh tokens: TTL 7 days
- Rate limit counters: TTL = window_seconds

### LLM Optimization
- Smart router: free tier → Haiku; paid → Haiku for simple, Sonnet for complex; business → Opus for complex
- Response caching in Redis (TTL 1h) — skip API call on cache hit
- Parallel tool execution via `asyncio.gather` where applicable
- Credit costs match API cost ratios: Haiku 1, Sonnet 3, Opus 15 (margin 54-62%)

### Concurrent Run Limits
| Tier | Max Concurrent Runs |
|------|---------------------|
| free | 3 |
| pro | 10 |
| business | 100 (effectively unlimited) |
