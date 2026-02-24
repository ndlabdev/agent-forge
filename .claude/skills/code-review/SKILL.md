---
name: code-review
description: Post-implementation code review checklist covering security audit, bug detection, and performance optimization. Use after completing a feature, before merging code, or when asked to review, audit, fix bugs, or optimize existing code.
allowed-tools: Read, Grep, Glob
---

# AgentForge — Code Review

## When to trigger
- After completing any feature or phase
- Before deploying to production
- When user asks to "review", "audit", "check", "fix", or "optimize"

## Review order
Always follow this sequence: Security → Bugs → Performance → Clean up

---

## 1. Security Audit

### Secrets & Config
- [ ] No hardcoded secrets, API keys, passwords, or tokens in source code
- [ ] No secrets in default values, comments, or log messages
- [ ] All sensitive config loaded from .env with no fallback defaults
- [ ] .env is listed in .gitignore
- [ ] No secrets leaked in error responses or stack traces

### Authentication & Authorization
- [ ] All protected endpoints require valid JWT token
- [ ] Token expiry is enforced (access: 15 min, refresh: 7 days)
- [ ] Refresh tokens are rotated after each use
- [ ] Password hashing uses bcrypt with 12+ rounds
- [ ] No user can access another user's resources (check user_id filtering)
- [ ] Admin-only routes are properly guarded

### Input Validation
- [ ] All request bodies validated with Pydantic schemas
- [ ] All path/query parameters have type constraints
- [ ] No raw user input passed to SQL queries (use ORM only)
- [ ] No raw user input used in file paths or shell commands
- [ ] Request body size is limited
- [ ] File uploads validated (type, size, extension)

### API Protection
- [ ] Rate limiting active on auth endpoints (login, register, forgot-password)
- [ ] Rate limiting active on expensive endpoints (agent run, LLM calls)
- [ ] CORS configured with specific origins (not wildcard *)
- [ ] Security headers present (X-Frame-Options, X-Content-Type-Options, HSTS)
- [ ] No sensitive data in URL query parameters (use POST body instead)

### Data Protection
- [ ] User API keys (BYOK) encrypted with AES-256-GCM before database storage
- [ ] Passwords never stored in plaintext or logged
- [ ] Sensitive fields excluded from API responses (password_hash, encrypted_key)
- [ ] Database connections use SSL in production
- [ ] No unnecessary data exposure in error messages

---

## 2. Bug Detection

### Common Python Bugs
- [ ] No mutable default arguments (def func(items=[]) is a bug)
- [ ] No bare `except:` — always catch specific exceptions
- [ ] No silent exception swallowing (except: pass)
- [ ] Async functions properly awaited (no missing await)
- [ ] No blocking calls in async context (no time.sleep, no sync I/O)
- [ ] Database sessions properly closed (use async context managers)

### Logic Bugs
- [ ] Edge cases handled: empty input, None values, zero, negative numbers
- [ ] Pagination works correctly with zero results
- [ ] Delete operations cascade properly (foreign key constraints)
- [ ] Credit deduction is atomic (no double-spend race condition)
- [ ] Agent run timeout actually stops execution
- [ ] Concurrent agent runs don't interfere with each other

### Error Handling
- [ ] All external API calls have timeout and retry logic
- [ ] LLM API failures return user-friendly error messages
- [ ] Database connection failures handled gracefully
- [ ] Redis connection failures don't crash the app (degrade gracefully)
- [ ] 404 returned for non-existent resources (not 500)
- [ ] Validation errors return 422 with clear field-level messages

---

## 3. Performance Optimization

### Database
- [ ] Indexes exist for all WHERE and ORDER BY columns
- [ ] No N+1 query problems (use joinedload or selectinload)
- [ ] Pagination is cursor-based (not offset-based)
- [ ] Only required columns selected (no SELECT * in hot paths)
- [ ] Connection pool configured (pool_size, max_overflow, pool_pre_ping)
- [ ] Long-running queries identified and optimized

### Caching
- [ ] Frequently accessed data cached in Redis (user profile, agent config)
- [ ] Cache TTLs are appropriate (not too long, not too short)
- [ ] Cache invalidated on data update
- [ ] LLM responses cached where appropriate
- [ ] Tool results cached with sensible TTL

### API Performance
- [ ] Response payloads are minimal (no unnecessary fields)
- [ ] Large lists are paginated
- [ ] Gzip compression enabled
- [ ] Static assets have cache headers
- [ ] Independent async operations run in parallel (asyncio.gather)
- [ ] Background tasks offloaded to Celery (not blocking request)

### LLM Cost
- [ ] Smart router directs simple tasks to cheapest model
- [ ] Token limits enforced per agent run
- [ ] Prompts are optimized (no unnecessary context)
- [ ] Duplicate LLM calls avoided (check cache first)
- [ ] BYOK users' requests don't incur platform cost

---

## 4. Clean Up

### Code Quality
- [ ] No unused imports
- [ ] No unused variables or functions
- [ ] No commented-out code left behind
- [ ] No TODO/FIXME without linked issue or clear plan
- [ ] No print() statements (use logger instead)
- [ ] No duplicate code (extract into shared utils)

### Type Safety
- [ ] All functions have type hints for parameters and return
- [ ] All Pydantic models have proper field types
- [ ] No `Any` type used without justification
- [ ] Optional fields explicitly marked as `| None`

### Documentation
- [ ] All public functions have docstrings
- [ ] Complex business logic has inline comments explaining WHY
- [ ] API endpoints have description for Swagger docs
- [ ] README is up to date with setup instructions

---

## Output Format
After reviewing, report findings as:

```
## Security Issues
- [CRITICAL] Description → Fix: ...
- [HIGH] Description → Fix: ...

## Bugs Found
- [BUG] Description → Fix: ...

## Performance Improvements
- [PERF] Description → Suggestion: ...

## Clean Up
- [CLEANUP] Description → Action: ...
```

Priority order for fixes: CRITICAL security → HIGH security → Bugs → Performance → Clean up