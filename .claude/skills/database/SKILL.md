---
name: database
description: Database schema, models, indexes, and migration guide for AgentForge. Use when creating models, writing queries, setting up database, running migrations, or working with SQLAlchemy and Alembic.
---

# AgentForge — Database

## Stack
- ORM: SQLAlchemy (async with asyncpg)
- Migrations: Alembic
- Database: PostgreSQL 16

## Tables

For full column details, see [schema.md](schema.md).

### users
Core user table with email, password_hash, tier (free/pro/business), credits balance.

### user_api_keys
BYOK storage. API keys encrypted with AES-256-GCM before storing.

### agents
User-created agents with system_prompt, model_preference, tools (JSONB), max_steps, max_budget.

### runs
Agent execution records with task, status (pending/running/success/error/timeout), steps (JSONB), cost tracking.

### credit_transactions
Credit ledger: purchase/usage/bonus/refund with balance_after for audit trail.

### agent_memories
Long-term agent knowledge stored as text + ChromaDB embedding reference.

## Key Indexes
```sql
CREATE INDEX idx_agents_user_active ON agents(user_id) WHERE is_active = true;
CREATE INDEX idx_runs_agent ON runs(agent_id, created_at DESC);
CREATE INDEX idx_runs_status ON runs(status) WHERE status IN ('pending', 'running');
```

## Rules
- All IDs are UUID with gen_random_uuid()
- All tables have created_at TIMESTAMPTZ DEFAULT NOW()
- Use cursor-based pagination (NEVER offset)
- Connection pool: pool_size=10, max_overflow=20
