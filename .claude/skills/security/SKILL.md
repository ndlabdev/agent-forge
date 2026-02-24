---
name: security
description: Security hardening, authentication, encryption, Docker security, server setup, and performance optimization for AgentForge. Use when implementing auth, encryption, rate limiting, caching, Docker config, or server deployment.
---

# AgentForge — Security & Performance

## Authentication
- JWT Access Token: 15 min expiry
- JWT Refresh Token: 7 days, rotate after each use
- Password: bcrypt 12 rounds (use `bcrypt` library directly — passlib is incompatible with bcrypt >= 4.x)
- Rate limit login: 5 attempts / 15 min / IP
- Rate limit register: 3 accounts / hour / IP

### Refresh Token Security (TODO — Phase 2)
Current Phase 1 returns both tokens in response body. Planned upgrade:
- Refresh token → set as HttpOnly + Secure + SameSite=Strict cookie (XSS-safe)
- Refresh token → also store in Redis with TTL for revocation support
- Refresh endpoint accepts both cookie and body (supports web + mobile/API clients)
- Access token stays in response body (used in Authorization header, 15min acceptable)

## Encryption
- Transit: TLS 1.3 (HTTPS everywhere)
- BYOK API keys: AES-256-GCM in database
- Secrets: .env only, no hardcode, no defaults for sensitive values

## API Security
- CORS whitelist specific domains
- Pydantic validation on all endpoints
- SQLAlchemy ORM only (no raw SQL)
- Rate limiting: per-user + per-IP via Redis
- Request size limit: 10MB

## Docker
- Non-root user (appuser)
- Read-only filesystem + tmpfs /tmp
- CPU/memory limits
- no-new-privileges

## Server (Production VPS)
- SSH key only, custom port, disable root
- UFW firewall (80, 443, SSH only)
- Fail2ban
- Auto security updates

## Performance

### Database
- Connection pool: pool_size=10, max_overflow=20, pool_pre_ping=True
- Indexes on all FKs and frequent queries
- Cursor-based pagination

### Redis Caching
- User profile: TTL 5 min
- Agent config: TTL 10 min
- Credit balance: TTL 1 min
- LLM responses: TTL 1 hour
- Tool results: TTL 30 min

### LLM Optimization
- Smart routing (70% cheapest model)
- Response caching
- Prompt compression
- Parallel tool execution (asyncio.gather)
- Streaming responses
