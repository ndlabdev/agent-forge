# User Signup — Email & Google OAuth

## Purpose

AgentForge supports two signup paths: classic email/password with mailed
verification, and OAuth via Google or GitHub. Both ultimately produce the same
artefact — a row in `users` plus a short-lived JWT access token (cookie-bound
refresh) — but they differ in identity proof, who owns the password, and how
existing accounts are reconciled. This document traces both end-to-end so that
support, security review, and onboarding-funnel debugging can refer to a
single source of truth.

## Actors

- **Visitor** — unauthenticated browser
- **Frontend** — Nuxt app, pages `/register`, `/login`, `/verify-email`,
  `/auth/callback`
- **Backend** — FastAPI router at `/api/v1/auth/*`
- **Redis** — short-lived stores for `oauth_state:{state}`,
  `verification_token:{user_id}`, `refresh_token:{user_id}`
- **Postgres** — `users` and `oauth_accounts` tables
- **SMTP relay** — outbound for verification email
- **Google OAuth** — `accounts.google.com` + `oauth2.googleapis.com`

---

## Happy path: email + password

```mermaid
sequenceDiagram
    autonumber
    participant V as Visitor
    participant FE as Frontend (/register)
    participant API as POST /auth/register
    participant DB as Postgres
    participant R as Redis
    participant SMTP
    participant VE as POST /auth/verify-email

    V->>FE: Open /register, fill name/email/password
    FE->>API: POST /api/v1/auth/register {email, password, name}
    API->>DB: SELECT users WHERE email=?
    DB-->>API: empty
    API->>DB: INSERT users (password_hash=bcrypt, is_verified=false)
    API->>R: SETEX verification_token:{user_id} 24h <jwt>
    API->>SMTP: send "Verify your email" link to user
    API-->>FE: 201 + {access_token, refresh cookie}
    FE-->>V: Redirect to / (signed in, banner: "Verify email")
    V->>FE: Click link in email -> /verify-email?token=<jwt>
    FE->>VE: POST /auth/verify-email {token}
    VE->>R: GETDEL verification_token:{user_id}
    VE->>DB: UPDATE users SET is_verified=true
    VE-->>FE: 200 {status: success}
    FE-->>V: "Email verified" toast
```

## Happy path: Google OAuth

```mermaid
sequenceDiagram
    autonumber
    participant V as Visitor
    participant FE as Frontend (/login)
    participant API as GET /auth/google
    participant R as Redis
    participant G as accounts.google.com
    participant CB as Frontend /auth/callback
    participant CBAPI as POST /auth/google/callback
    participant DB as Postgres

    V->>FE: Click "Sign in with Google"
    FE->>API: window.location = /api/v1/auth/google
    API->>R: SETEX oauth_state:{state} 300s "1"
    API-->>V: 302 -> accounts.google.com?state=google:{state}&...
    V->>G: Choose account, grant scope
    G-->>V: 302 -> FRONTEND_URL/auth/callback?code=...&state=google:{state}
    V->>CB: Loads /auth/callback
    CB->>CBAPI: POST /auth/google/callback?code=...&state=...
    CBAPI->>R: GETDEL oauth_state:{state} (must equal "1")
    CBAPI->>G: POST oauth2.googleapis.com/token (exchange code)
    G-->>CBAPI: access_token
    CBAPI->>G: GET userinfo
    G-->>CBAPI: {id, email, name, picture}
    CBAPI->>DB: SELECT users JOIN oauth_accounts WHERE provider_id=?
    alt First sign-in for this Google account
        CBAPI->>DB: INSERT users (is_verified=true, password_hash=null)
        CBAPI->>DB: INSERT oauth_accounts (provider=google, provider_id)
    end
    CBAPI-->>CB: 200 {access_token} + Set-Cookie refresh_token
    CB-->>V: navigateTo('/')
```

---

## Step-by-step narrative

**Email path.** The visitor submits `/register`; the backend re-checks the
email uniqueness (a partial unique index also enforces this at the DB level),
hashes the password with bcrypt, and inserts the row with `is_verified=false`.
The user is logged in immediately — the JWT is issued before verification —
because forcing email-click before any product touch is a measured drop in
funnel conversion. Verification is required only for sensitive operations
(e.g. linking OAuth to an existing account). A one-shot JWT is generated,
stored in Redis under `verification_token:{user_id}` with a 24h TTL, and
mailed as a link to `/verify-email?token=…`. The frontend `/verify-email`
page POSTs the token back; the backend pops the Redis key (idempotent — a
re-click returns "Email already verified" rather than failing) and sets
`is_verified=true`.

**Google OAuth path.** Clicking "Sign in with Google" is a same-tab navigation
to `GET /auth/google` (not an XHR — Google's authorisation server requires a
top-level redirect). The backend mints a random `state` (32 bytes URL-safe),
prefixes it with `google:`, stores it in Redis with a 5-minute TTL, and 302s
to `accounts.google.com`. After the user grants consent Google bounces back
to `FRONTEND_URL/auth/callback?code=…&state=…`. The frontend's `callback.vue`
extracts the params, picks the provider from the `state` prefix, and POSTs to
`/auth/google/callback`. The backend verifies the state with `GETDEL`
(single-use, defends against replay and CSRF), exchanges the code with Google
for an access token, fetches the userinfo profile, then runs
`_oauth_upsert_user` to either return an existing user, link a new provider to
an existing verified account, or create a fresh `users + oauth_accounts` pair
with `is_verified=true` (Google has already verified the email — we don't
re-mail). Tokens are issued via the shared `issue_tokens` helper used by
password login.

The frontend stores the access token in an in-memory `useState('access-token')`
ref. The refresh token is set as an httpOnly cookie scoped to
`/api/v1/auth/refresh`. Subsequent requests carry the access token in the
`Authorization` header; the API plugin transparently calls `/auth/refresh` on
401 and retries.

## Files involved

- Backend register/login/verify: `backend/app/api/v1/auth.py:84` (register),
  `auth.py:235` (verify_email), `auth.py:118` (login)
- Backend OAuth: `backend/app/api/v1/auth.py:526` (google start), `auth.py:547`
  (google callback), `auth.py:435` (`_oauth_upsert_user`)
- Token issuance helper: `backend/app/api/v1/_auth_helpers.py` (`issue_tokens`,
  `issue_2fa_challenge`)
- Redis token store: `backend/app/core/redis_client.py`
  (`store_verification_token`, `verify_verification_token`,
  `revoke_refresh_token`)
- Email send: `backend/app/utils/email.py` (`send_email`)
- Frontend register: `frontend/app/pages/register.vue:8`
  (`useRegisterMutation`)
- Frontend OAuth start: `frontend/app/pages/login.vue:33` (Google button)
- Frontend OAuth callback: `frontend/app/pages/auth/callback.vue`
- Frontend verify page: `frontend/app/pages/verify-email.vue`

## Error paths

- **Email already registered** — `POST /auth/register` returns 409 with
  `code=EMAIL_EXISTS`. The frontend surfaces a field-level error on the email
  input rather than a global toast.
- **Verification token expired / re-used** — `POST /auth/verify-email`
  returns 400 `TOKEN_EXPIRED`. The frontend offers a "Resend verification"
  button (calls `POST /auth/resend-verification`, which is itself rate-limited
  per-user).
- **OAuth state expired or tampered** — 400 "Invalid or expired OAuth state"
  (`auth.py:560`). The callback page shows an error toast and bounces to
  `/login`. State has a 5-minute TTL; users who leave the Google consent page
  open too long hit this.
- **Email exists but unverified, Google sign-in attempted** — `auth.py:468`
  returns 409 `UNVERIFIED_ACCOUNT_EXISTS`; we also fire a new verification
  email in the background so the user has a path forward without linking an
  unverified shell account to a real Google identity (account-takeover
  defence).
- **OAuth account already linked to a different user** — when the unique
  index on `(provider, provider_id)` fires, the `IntegrityError` branch in
  `_oauth_upsert_user` retries once, then surfaces 409 "Account linking
  conflict. Please try again." Realistically this only triggers in a race
  between two near-simultaneous OAuth callbacks for the same Google account.
- **2FA enabled** — both paths short-circuit via `issue_2fa_challenge`
  returning `{requires_2fa: true, session_token}` and the frontend redirects
  to `/login?2fa_session=…` to collect the TOTP code.

## Observability

- Structured log keys to grep: `user_registered`, `login_success`,
  `login_failed`, `login_disabled`, `oauth_login`, `oauth_failed`,
  `refresh_token_reuse`, `set_password`.
- Suspicious patterns: `refresh_token_reuse user=<id>` means a previously
  rotated refresh token was presented again — Redis state shows the new token
  is the canonical one, so this triggers `blacklist_all_user_tokens` + force
  logout. Investigate as possible token theft.
- Audit log: every `register` and `login` writes an `audit_logs` row via
  `record_audit` with the source IP and user agent.
- Frontend: the OAuth callback page logs to console on parse errors and shows
  a toast; check browser DevTools network tab for the
  `/auth/google/callback` response payload.
