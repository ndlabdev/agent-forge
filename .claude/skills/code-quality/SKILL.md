---
name: code-quality
description: Code quality standards, clean code principles, optimization patterns, and professional coding practices for AgentForge. Use when writing any code, refactoring, reviewing, or optimizing existing code.
---

# AgentForge — Code Quality Standards

## Clean Code Principles
- Every function does ONE thing and does it well
- Functions should be short — ideally under 20 lines
- No magic numbers or strings — use constants with clear names
- No nested callbacks or deeply nested if/else — refactor early
- Remove dead code, unused imports, commented-out code
- DRY (Don't Repeat Yourself) — extract shared logic into utils
- Fail fast — validate inputs at the top of functions, return early

## Naming
- Names should reveal intent — a reader should understand without comments
- Boolean variables: use `is_`, `has_`, `can_` prefix (is_active, has_permission)
- Functions: use verb + noun (create_agent, get_user_by_id, validate_token)
- Avoid abbreviations — use `transaction` not `tx`, `configuration` not `cfg`
- Collections: use plural (users, agent_ids, active_runs)

## Type Hints (mandatory)
```python
# Every function must have full type hints
async def get_agent_by_id(agent_id: UUID, user_id: UUID) -> Agent | None:
    ...

# Use specific types, not Any
def calculate_cost(tokens: int, model: str) -> Decimal:
    ...

# Complex types: use TypeAlias or custom types
from typing import TypeAlias
AgentConfig: TypeAlias = dict[str, str | int | list[str]]
```

## Docstrings
```python
# All public functions and classes must have docstrings
async def create_agent(user_id: UUID, data: AgentCreate) -> Agent:
    """Create a new agent for the given user.

    Args:
        user_id: The owner's user ID.
        data: Validated agent creation data.

    Returns:
        The newly created Agent instance.

    Raises:
        AgentLimitError: If user has reached max agent count.
    """
```

## Error Handling
```python
# Use custom exceptions, not generic ones
class AgentNotFoundError(Exception):
    pass

class InsufficientCreditsError(Exception):
    pass

# Handle errors explicitly, never bare except
try:
    result = await llm_client.generate(prompt)
except httpx.TimeoutException:
    logger.warning("LLM request timed out", extra={"model": model})
    raise LLMTimeoutError(f"Request to {model} timed out")
except httpx.HTTPStatusError as e:
    logger.error("LLM API error", extra={"status": e.response.status_code})
    raise LLMAPIError(f"API returned {e.response.status_code}")
```

## Async Patterns
```python
# Parallel execution when tasks are independent
results = await asyncio.gather(
    fetch_user(user_id),
    fetch_agent(agent_id),
    fetch_credits(user_id),
)

# Use async context managers for resources
async with get_db_session() as session:
    user = await session.get(User, user_id)

# Never block the event loop — no time.sleep(), no sync I/O
await asyncio.sleep(1)  # correct
```

## FastAPI Patterns
```python
# Use dependency injection
async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    ...

# Use Pydantic response models for auto-documentation
@router.get("/agents/{agent_id}", response_model=AgentResponse)
async def get_agent(
    agent_id: UUID,
    current_user: User = Depends(get_current_user),
) -> AgentResponse:
    ...

# Use status codes explicitly
from fastapi import status

@router.post("/agents", status_code=status.HTTP_201_CREATED)
async def create_agent(...):
    ...
```

## Project Structure Patterns
```python
# Imports order: stdlib → third-party → local
import asyncio
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.user import User
from app.schemas.agent import AgentCreate, AgentResponse
```

## Performance Patterns
- Cache expensive operations (LLM calls, DB queries) in Redis
- Use database indexes for every WHERE and ORDER BY column
- Use select only needed columns, not SELECT *
- Use bulk operations for multiple inserts/updates
- Use connection pooling for database and HTTP clients
- Stream large responses instead of loading into memory
- Use background tasks for non-blocking operations

## Code Smells to Avoid
- Functions with more than 3 parameters — use Pydantic model instead
- Boolean parameters — split into two functions
- Global mutable state — use dependency injection
- String concatenation for queries — use parameterized queries
- Returning None silently — raise explicit exceptions
- Catching Exception broadly — catch specific exceptions
- Mixing business logic with route handlers
