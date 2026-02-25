---
name: api-design
description: API endpoints, response format, authentication flow, and route conventions for AgentForge. Use when creating API routes, handling requests/responses, implementing auth, or designing new endpoints.
---

# AgentForge — API Design

## Base URL
- Health: `/api/health` (no versioning)
- All other routes: `/api/v1/...`

## Implemented Endpoints

### Auth
```
POST /api/v1/auth/register      → 201 { access_token, refresh_token }
POST /api/v1/auth/login         → 200 { access_token, refresh_token }
POST /api/v1/auth/refresh       → 200 { access_token, refresh_token }
```
- Refresh token also set as HttpOnly cookie on `register` and `login`
- `/refresh` reads token from cookie first, falls back to `refresh_token` in body

### Users
```
GET  /api/v1/users/me           → 200 { id, email, name, tier, credits, is_verified, created_at }
```

### Agents
```
GET    /api/v1/agents           → 200 { data: [...], meta: { next_cursor } }
POST   /api/v1/agents           → 201 { data: AgentOut }
GET    /api/v1/agents/{id}      → 200 { data: AgentOut }
PUT    /api/v1/agents/{id}      → 200 { data: AgentOut }
DELETE /api/v1/agents/{id}      → 204
```

### Runs
```
POST   /api/v1/agents/{id}/run  → 201 { data: RunOut }
GET    /api/v1/runs             → 200 { data: [...], meta: { next_cursor } }
GET    /api/v1/runs/{id}        → 200 { data: RunOut }
WS     /api/v1/runs/{id}/ws?token=<access_token>   → WebSocket stream
```

### WebSocket Events (`/runs/{id}/ws`)
Token passed as query param (browsers cannot send custom headers in WS).
```json
{ "event": "status_change", "data": { "status": "running" } }
{ "event": "step_start",    "data": { "step": 1, "model": "claude-haiku-4-5-20251001" } }
{ "event": "tool_call",     "data": { "step": 1, "tool": "web_search" } }
{ "event": "tool_result",   "data": { "step": 1, "tool": "web_search", "ok": true } }
{ "event": "done",          "data": { "status": "success", "result": "..." } }
```
If run is already complete when client connects → `done` event sent immediately.

## Response Format

### Success
```json
{
    "status": "success",
    "data": { ... },
    "meta": { "next_cursor": "abc123" }
}
```

### Error
```json
{
    "status": "error",
    "error": { "code": "INSUFFICIENT_CREDITS", "message": "..." }
}
```

## Authentication
- Header: `Authorization: Bearer <access_token>` on all protected endpoints
- Access Token: 15 min expiry
- Refresh Token: 7 days expiry, rotated on every use
- WebSocket: `?token=<access_token>` query param (no custom headers in WS)

## Pagination
Cursor-based (never offset):
```
GET /api/v1/agents?limit=20&cursor=<opaque_base64>
→ { "data": [...], "meta": { "next_cursor": "..." } }
```
`next_cursor` is `null` when no more pages.

## Rate Limits
| Endpoint | Limit |
|----------|-------|
| POST /auth/register | 3 / hour / IP |
| POST /auth/login | 5 / 15 min / IP |
| POST /agents/{id}/run | 10 / min / user |
| WS /runs/{id}/ws | 20 connections / min / user |

## Error Codes
| Code | HTTP | Description |
|------|------|-------------|
| `EMAIL_EXISTS` | 409 | Email already registered |
| `INVALID_CREDENTIALS` | 401 | Wrong email or password |
| `INVALID_TOKEN` | 401 | JWT invalid or expired |
| `MISSING_TOKEN` | 401 | No refresh token provided |
| `REFRESH_TOKEN_INVALID` | 401 | Token reuse detected — all sessions revoked |
| `USER_NOT_FOUND` | 401 | User inactive or deleted |
| `AGENT_NOT_FOUND` | 404 | Agent not found or not owned by user |
| `RUN_NOT_FOUND` | 404 | Run not found or not owned by user |
| `INSUFFICIENT_CREDITS` | 402 | Not enough credits to run |
| `CONCURRENT_LIMIT_EXCEEDED` | 429 | Max 3 active runs at a time |
| `RATE_LIMIT_EXCEEDED` | 429 | Too many requests |
