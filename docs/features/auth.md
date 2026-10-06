# Authentication & Identity

## 1. Purpose

The auth subsystem is AgentForge's front door: it issues, verifies, and revokes the credentials every other feature relies on to identify a user and check authorization. It supports human logins (password, OAuth, 2FA) and machine logins (BYOK platform API keys), all routed through a single `User` record so downstream code sees one identity shape.

## 2. Mechanisms supported

| Mechanism | Code path | Notes |
|---|---|---|
| Email + password | `backend/app/api/v1/auth.py:84,235,118,158` | Bcrypt cost 12. |
| Google OAuth | `backend/app/api/v1/auth.py:526,547` | Account linking by verified email. |
| GitHub OAuth | `backend/app/api/v1/auth.py:619,637` | Falls back to `/user/emails` for verified primary. |
| 2FA TOTP | `backend/app/api/v1/two_factor.py:114,150,252` | RFC 6238, valid_window=1 (±30s skew). |
| 2FA backup codes | `two_factor.py:289` | 10 hex codes, SHA-256 hashed, single-use. |
| BYOK platform API keys | `backend/app/api/deps.py:235` | `X-API-Key`, SHA-256 hashed, scoped, tier-limited. |

Signup creates a `User` row with `is_verified=False` and emails a one-time verification token. Login validates the password and either (a) issues a JWT pair, or (b) if `totp_enabled`, returns a short-lived 2FA session token traded at `/2fa/verify` for the real pair. OAuth callbacks upsert by `(provider, provider_id)` in `oauth_accounts`, linking by verified email when applicable (`backend/app/models/oauth_account.py:10`).

## 3. JWT design

Token plumbing lives in `backend/app/utils/security.py`. Both tokens use HS256.

- **Access token** — 15 min default (`JWT_ACCESS_TOKEN_EXPIRES=900`, `config.py:24`). Carries `sub`, `email`, `type=access`, `jti`, `iat`, `exp`. The `jti` enables single-token revocation via a Redis blacklist; `iat` is checked against a per-user revocation timestamp (`deps.py:55`).
- **Refresh token** — 7 days default (`JWT_REFRESH_TOKEN_EXPIRES=604800`). Carries `sub`, `type=refresh`, `jti`, `exp`. Stored in Redis under a per-user key; the live token must match exactly (`auth.py:196`). Every successful `/refresh` invalidates the old token and issues a new pair — **refresh rotation** (`auth.py:215`).
- **Refresh delivery** — HTTP-only `Secure` cookie scoped to `path=/api/v1/auth/refresh`, `SameSite=strict` (`_auth_helpers.py:22`). Body-token fallback exists for M2M clients.
- **Key rotation** — `JWT_SECRET_KEY` signs new tokens; `JWT_SECRET_KEY_PREVIOUS` verifies old ones during the grace window. Each token carries a `kid` header derived from `sha256(secret)[:8]` so verification picks the right key in O(1) (`security.py:46,118`).
- **Logout** — sets a per-user Redis revocation marker keyed by `(user_id, iat_threshold)`. Any access token issued before that timestamp is rejected regardless of TTL.
- **Theft detection** — if the presented refresh token doesn't match Redis, we assume reuse-after-theft and **revoke everything** for that user (`auth.py:197`).

## 4. CSRF strategy

`Authorization: Bearer` JWT is intrinsically CSRF-safe — browsers don't auto-attach headers cross-origin. The only auth endpoint that reads from a cookie is `POST /auth/refresh`, and it requires the custom `X-Requested-With` header when used in cookie mode (`auth.py:172`). That header cannot be set by a cross-site form post, and adding it via `fetch()` triggers a CORS preflight that the server rejects for untrusted origins. Body-token clients (M2M) skip the check since they're not browsers.

## 5. Email verification flow

```mermaid
sequenceDiagram
    actor U as User
    participant FE as Frontend
    participant API as Backend
    participant R as Redis
    participant SMTP

    U->>FE: Submit signup form
    FE->>API: POST /auth/register
    API->>API: bcrypt hash, INSERT user (unverified)
    API->>R: SET verify:{uid}=token (24h)
    API->>SMTP: Send /verify-email?token=...
    API-->>FE: 201 {access_token} + refresh cookie
    Note over U,FE: Logged in but unverified
    U->>FE: Click email link
    FE->>API: POST /auth/verify-email {token}
    API->>R: GETDEL verify:{uid} (single-use)
    API->>API: UPDATE users SET is_verified=true
    API-->>FE: 200 {verified}
```

## 6. OAuth flow (Google)

```mermaid
sequenceDiagram
    actor U as User
    participant FE as Frontend
    participant API as Backend
    participant R as Redis
    participant G as Google

    U->>FE: Click "Continue with Google"
    FE->>API: GET /auth/google
    API->>R: SETEX oauth_state:{state} 300
    API-->>FE: 302 → accounts.google.com?state=google:{state}
    U->>G: Approve openid+email+profile
    G-->>FE: Redirect /auth/callback?code=&state=
    FE->>API: POST /auth/google/callback
    API->>R: GETDEL oauth_state:{state} (anti-replay)
    API->>G: Exchange code → userinfo
    G-->>API: {id, email, name, picture}
    API->>API: _oauth_upsert_user
    alt (provider, provider_id) match
        API->>API: existing OAuth login
    else email match AND verified
        API->>API: link new OAuthAccount
    else email match AND NOT verified
        API-->>FE: 409 UNVERIFIED_ACCOUNT_EXISTS
    else no match
        API->>API: create User (verified=true) + OAuthAccount
    end
    alt totp_enabled
        API-->>FE: 200 {session_token} (2FA challenge)
    else
        API-->>FE: 200 {access_token} + refresh cookie
    end
```

## 7. 2FA setup flow

```mermaid
sequenceDiagram
    actor U as User
    participant FE as Frontend
    participant API as Backend
    participant DB as Postgres
    participant App as Authenticator

    U->>FE: Settings → Enable 2FA + password
    FE->>API: POST /auth/2fa/setup {password}
    API->>API: re-auth password, pyotp.random_base32()
    API->>API: build otpauth:// URI, render QR PNG → base64
    API->>DB: UPDATE users SET totp_secret=<encrypted>
    API-->>FE: 200 {secret, otpauth_url, qr_code}
    U->>App: Scan QR
    App-->>U: 6-digit code
    U->>FE: Enter code
    FE->>API: POST /auth/2fa/confirm {code}
    API->>API: decrypt secret, TOTP.verify(window=1)
    API->>API: generate 10 backup codes, hash each
    API->>DB: SET totp_enabled=true, backup_codes=[...]
    API-->>FE: 200 {backup_codes} (shown once)
```

After enabling 2FA, subsequent logins receive a `session_token` (5 min TTL, `type=2fa_session`) instead of access tokens. The client trades it at `/auth/2fa/verify` with a 6-digit code, or `/auth/2fa/verify-backup` with a backup code; either path issues the JWT pair and atomically revokes the 2FA session (`two_factor.py:75`).

## 8. Rate limits

All limits use a Redis sorted-set sliding window (`backend/app/core/rate_limit.py:20`).

| Endpoint | Limit | Window | Scope | Source |
|---|---|---|---|---|
| `POST /auth/register` | 3 | 1 h | per IP | `rate_limit.py:101` |
| `POST /auth/login` | 5 | 15 min | per IP | `rate_limit.py:106` |
| `POST /auth/refresh` | 60 / session · 600 / IP · 30 invalid tokens / IP | 15 min | per login session (+ IP ceilings) | `rate_limit.py` (`refresh_*_rate_limit`) |
| `POST /auth/verify-email` | 5 | 15 min | per IP | `rate_limit.py:259` |
| `POST /auth/resend-verification` | 3 | 1 h | per user | `rate_limit.py:145` |
| `POST /auth/forgot-password` | 3 | 1 h | per IP | `rate_limit.py:151` |
| `POST /auth/reset-password` | 5 | 1 h | per IP | `rate_limit.py:156` |
| `POST /users/me/change-password` | 5 | 15 min | per user | `rate_limit.py:133` |
| `POST /auth/set-password` | 3 | 1 h | per user | `rate_limit.py:184` |
| `GET /auth/{google,github}/callback` | 10 | 15 min | per IP | `rate_limit.py:179` |
| `POST /auth/2fa/setup,confirm,disable,backup-codes` | 5 | 1 h | per user | `rate_limit.py:195` |
| `POST /auth/2fa/verify,verify-backup` | 5 | 15 min | per IP | `rate_limit.py:190` |

Per-IP limits use a trust-aware `X-Forwarded-For` walker (`rate_limit.py:45`) so a spoofed header can't pin counters onto a victim — only hops from `TRUSTED_PROXIES` are unwrapped.

## 9. Security checklist

What we do today:

- **Bcrypt cost 12** for passwords (`security.py:35`).
- `JWT_SECRET_KEY` validated **≥ 32 chars** at startup (`config.py:92`).
- **Refresh rotation** on every `/refresh`, atomic (compare-and-rotate in Redis). Within 30 s of a rotation the previous token gets the *same* new token back (other tabs refreshing at once, or a reload that aborted the response); after that, presenting it is a reuse and revokes that session (`auth.py`, `redis_client.rotate_refresh_token`).
- `TRUSTED_PROXIES` accepts addresses and CIDR ranges (comma-separated or JSON); `docker-compose.prod.yml` trusts its own fixed subnet (`APP_SUBNET`, default `172.28.0.0/24`) so Caddy's `X-Forwarded-For` is honoured. A private address sending XFF without being trusted is logged once (`untrusted_proxy`).
- The frontend logs out only when refresh returns **401**; 429 waits for `Retry-After`, network errors / 5xx retry with backoff and show a *Connection problem* notice.
- **JWT key rotation** with a `kid`-header keyring for zero-downtime secret swaps (`security.py:46`).
- **CSRF guard** on the only cookie-using endpoint via `X-Requested-With` (`auth.py:172`).
- **Audit log** captures IP + User-Agent on register/login (`auth.py:108`, `:149`).
- **Brute-force throttling** via per-IP and per-user sliding-window rate limits.
- **No tokens in URL query** for WebSockets — access token rides in the WS subprotocol header to stay out of access logs.
- **TOTP secrets encrypted** (Fernet), **backup codes SHA-256 hashed** (`two_factor.py:55`, `:135`).
- **Constant-time `/forgot-password`** response to defeat email enumeration (`auth.py:306`).
- **2FA gate on `/set-password`** stops a stolen token from welding a password onto an OAuth-only account (`auth.py:389`).
- **OAuth state** is a 32-byte token in Redis (5 min TTL), atomically consumed with `GETDEL` (`auth.py:424`).
- **No auto-link to unverified local accounts** — blocks takeover via "sign up as victim@x then verify with Google" (`auth.py:463`).

What we don't (yet):

- **Hardware key / WebAuthn / FIDO2** — only TOTP.
- **Magic-link / passwordless email login**.
- **Per-session listing & revocation** beyond the bulk `/users/me/revoke-sessions`.
- **Anomaly-based lockout** (geo, device fingerprint).

## 10. API endpoints reference

All paths are prefixed `/api/v1`. "Auth" column: `none` = public, `bearer` = JWT required, `bearer+pw` = JWT + password re-auth in body.

| Method | Path | Summary | Auth |
|---|---|---|---|
| POST | `/auth/register` | Create account, send verify email, issue tokens | none |
| POST | `/auth/login` | Email/password login (may return 2FA challenge) | none |
| POST | `/auth/refresh` | Rotate refresh + issue new access token | refresh cookie or body |
| POST | `/auth/logout` | Revoke all tokens for current user | bearer |
| POST | `/auth/verify-email` | Consume verification token | none |
| POST | `/auth/resend-verification` | Resend verify email to current user | bearer |
| POST | `/auth/forgot-password` | Request reset email (constant-time) | none |
| POST | `/auth/reset-password` | Consume reset token, set new password | none |
| POST | `/auth/set-password` | Set password on OAuth-only account | bearer (+ TOTP if 2FA on) |
| GET | `/auth/google` | Redirect to Google consent | none |
| POST | `/auth/google/callback` | Exchange code, upsert user, issue tokens | none |
| GET | `/auth/github` | Redirect to GitHub consent | none |
| POST | `/auth/github/callback` | Exchange code, upsert user, issue tokens | none |
| POST | `/auth/2fa/setup` | Generate TOTP secret + QR | bearer+pw |
| POST | `/auth/2fa/confirm` | Verify first code, enable 2FA, return backup codes | bearer |
| POST | `/auth/2fa/disable` | Disable 2FA, clear secrets and backup codes | bearer+pw |
| POST | `/auth/2fa/backup-codes` | Regenerate backup codes | bearer+pw |
| POST | `/auth/2fa/verify` | Trade 2FA session + TOTP for JWT pair | session token |
| POST | `/auth/2fa/verify-backup` | Trade 2FA session + backup code for JWT pair | session token |
| GET | `/users/me` | Current user profile | bearer |
| PATCH | `/users/me` | Update name, settings | bearer |
| POST | `/users/me/change-password` | Change password (requires old) | bearer |
| POST | `/users/me/revoke-sessions` | Revoke all refresh + access tokens | bearer |
| DELETE | `/users/me` | Permanently delete account | bearer |

Programmatic clients can pass `X-API-Key: pk_…` instead of a Bearer JWT on any endpoint that depends on `get_current_user_or_api_key` (`deps.py:304`). Keys carry scopes and a tier-based rate limit (`free=60`, `pro=300`, `business=600` req/min — `rate_limit.py:237`).

## 11. Common errors

All responses use the shape `{"detail": {"code": "...", "message": "..."}}` and an appropriate HTTP status.

| Code | HTTP | Meaning | Fix |
|---|---|---|---|
| `EMAIL_EXISTS` | 409 | Email already registered | Log in or reset password |
| `INVALID_CREDENTIALS` | 401 | Wrong email/password | Verify or reset password |
| `ACCOUNT_DISABLED` | 403 | `is_active=false` | Contact admin |
| `CSRF_REQUIRED` | 403 | Cookie refresh without `X-Requested-With` | Add header from same-origin JS |
| `MISSING_TOKEN` | 401 | No cookie + no body token on refresh | Send a refresh token |
| `INVALID_TOKEN` | 401 | JWT verification failed or wrong `type` | Re-login |
| `REFRESH_TOKEN_INVALID` | 401 | Refresh didn't match Redis (theft / rotation lost) | Re-login (all sessions revoked) |
| `TOKEN_REVOKED` | 401 | JTI blacklisted or `iat` ≤ revocation marker | Re-login |
| `TOKEN_EXPIRED` | 400 | Verify/reset link expired or used | Request a new link |
| `USER_NOT_FOUND` | 401/404 | User missing or inactive | Re-register or contact support |
| `ALREADY_VERIFIED` | 400 | Resend on a verified account | No action needed |
| `SOCIAL_LOGIN` | 400 | Reset password on OAuth-only account | Log in via OAuth, then `set-password` |
| `PASSWORD_ALREADY_SET` | 400 | `set-password` on an account with one | Use `change-password` |
| `TOTP_REQUIRED` / `INVALID_TOTP` | 403 | TOTP missing or wrong on `set-password` | Provide current 6-digit code |
| `2FA_ALREADY_ENABLED` / `2FA_NOT_ENABLED` / `2FA_NOT_INITIATED` | 400 | 2FA state mismatch | Match the call to current 2FA state |
| `INVALID_CODE` | 400/401 | TOTP or backup code mismatch | Fresh code; check device clock |
| `SESSION_EXPIRED` | 401 | 2FA session (5 min) expired/consumed | Log in again for new challenge |
| `NO_BACKUP_CODES` | 400 | All backup codes used | Use TOTP, regenerate after login |
| `UNVERIFIED_ACCOUNT_EXISTS` | 409 | OAuth matched an unverified local account | Verify email, retry |
| `INVALID_API_KEY` / `EXPIRED_API_KEY` | 401 | Bad/expired `X-API-Key` | Re-issue key |
| `INSUFFICIENT_SCOPE` | 403 | API key lacks scope | Re-issue with required scopes |
| `AUTH_REQUIRED` | 401 | Dual-auth dep got neither bearer nor key | Send `Authorization` or `X-API-Key` |
| `RATE_LIMIT_EXCEEDED` | 429 | Sliding window full | Honor `Retry-After` |
