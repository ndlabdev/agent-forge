---
name: code-rules
description: Coding conventions, security rules, naming standards, and dependency management for AgentForge. Use when writing code, creating files, adding packages, or reviewing code quality.
---

# AgentForge — Code Rules

## Security Rules (MUST follow)
- NEVER hardcode secrets, keys, passwords in code
- Sensitive config (SECRET_KEY, DATABASE_URL, JWT_SECRET_KEY, API keys) declared as `str` with NO default value → must exist in .env
- Non-sensitive config (APP_ENV, DEBUG, token expires) may have defaults
- User API keys (BYOK): encrypt AES-256-GCM before storing in DB
- Passwords: bcrypt 12 rounds
- Use SQLAlchemy ORM only (NO raw SQL) → prevent SQL injection

## Code Style
- Async everywhere: `async def` + `await` for all endpoints and DB queries
- Type hints on all function parameters and return types
- Pydantic schema for all request/response validation
- Cursor-based pagination (NEVER use offset)

## Architecture
- `app/api/` — Route handlers (thin: validate → call core → return response)
- `app/core/` — Business logic (agent engine, LLM router, memory)
- `app/models/` — SQLAlchemy models (one file per table)
- `app/schemas/` — Pydantic schemas (one file per resource)
- `app/utils/` — Helpers (security, logger, rate limit)
- `app/workers/` — Celery tasks
- `app/tools/` — Agent tools

## Naming
- Files: `snake_case` (user.py, agent_run.py)
- Classes: `PascalCase` (User, AgentRun)
- Functions: `snake_case` (create_agent, get_user_by_id)
- Constants: `UPPER_SNAKE_CASE` (MAX_STEPS, DEFAULT_MODEL)
- API routes: `kebab-case` (/api/v1/api-keys)

## Dependencies
- Add new packages to requirements.txt
- Install command: `pip3 install "fastapi[standard]"` (use pip3, NOT pip)
- Minimize dependencies — prefer what's already in the stack

## Workflow
- Work in small steps, one task at a time
- Complete and test current step before moving to next
- Do not create multiple files at once
- Do not code features that are not needed yet
- When creating files: use terminal commands only (mkdir, touch), show code separately
- Briefly explain what each step does and why

## Language
- All code, comments, docstrings, variable names, error messages, and log messages must be in English
- No Vietnamese or any other language in source code
- Git commit messages must be in English
- Only user-facing content (UI text, email templates) may be multilingual