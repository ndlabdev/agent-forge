---
name: api-design
description: API endpoints, response format, authentication flow, and route conventions for AgentForge. Use when creating API routes, handling requests/responses, implementing auth, or designing new endpoints.
---

# AgentForge — API Design

## Base URL
- Health: `/api/health` (no versioning)
- All other routes: `/api/v1/...`

## Endpoints

### Auth
```
POST /api/v1/auth/register
POST /api/v1/auth/login          → returns JWT access + refresh tokens
POST /api/v1/auth/refresh        → rotate refresh token
POST /api/v1/auth/forgot-password
POST /api/v1/auth/verify-email
```

### Agents
```
GET    /api/v1/agents
POST   /api/v1/agents
GET    /api/v1/agents/{id}
PUT    /api/v1/agents/{id}
DELETE /api/v1/agents/{id}
```

### Runs
```
POST   /api/v1/agents/{id}/run
GET    /api/v1/runs
GET    /api/v1/runs/{id}
POST   /api/v1/runs/{id}/cancel
WS     /api/v1/runs/{id}/stream    → WebSocket realtime logs
```

### Tools, Billing, Settings
See [endpoints.md](endpoints.md) for full list.

## Response Format

### Success
```json
{
    "status": "success",
    "data": { ... },
    "meta": { "total": 50, "next_cursor": "abc123" }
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
- Header: `Authorization: Bearer <access_token>`
- Access Token: 15 min expiry
- Refresh Token: 7 days expiry, rotate on use
- Rate limit login: 5 attempts / 15 min / IP
