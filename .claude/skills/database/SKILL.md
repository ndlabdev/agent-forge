---
name: database
description: Database schema, models, indexes, and migration guide for AgentForge. Use when creating models, writing queries, setting up database, running migrations, or working with SQLAlchemy and Alembic.
---

# AgentForge — Database

## Stack
- ORM: SQLAlchemy 2.0 (async with asyncpg, mapped_column style)
- Migrations: Alembic
- Database: PostgreSQL 16

## Tables

### users (`app/models/user.py`)
| Column | Type | Notes |
|--------|------|-------|
| id | UUID (string) | PK, default uuid4() |
| email | VARCHAR(255) | unique, indexed |
| password_hash | VARCHAR(255) | bcrypt 12 rounds |
| name | VARCHAR(100) | nullable |
| tier | VARCHAR(20) | "free" / "pro" / "business", default "free" |
| credits | INTEGER | default 100, CHECK >= 0 |
| is_verified | BOOLEAN | default false |
| is_active | BOOLEAN | default true |
| last_login_at | TIMESTAMPTZ | nullable |
| created_at | TIMESTAMPTZ | server_default now() |
| updated_at | TIMESTAMPTZ | server_default now(), onupdate now() |

### user_api_keys (`app/models/user_api_key.py`)
BYOK storage. API keys encrypted with AES-256-GCM before storing.
| Column | Type | Notes |
|--------|------|-------|
| id | UUID | PK |
| user_id | FK → users | CASCADE delete |
| provider | VARCHAR | e.g. "anthropic" |
| encrypted_key | VARCHAR | AES-256-GCM encrypted |
| is_active | BOOLEAN | default true |

### agents (`app/models/agent.py`)
| Column | Type | Notes |
|--------|------|-------|
| id | UUID | PK |
| user_id | FK → users | CASCADE delete |
| name | VARCHAR(100) | |
| description | VARCHAR(5000) | nullable |
| system_prompt | TEXT(50000) | |
| model_preference | VARCHAR(50) | "auto" / specific model ID |
| tools | JSONB | array of tool names |
| max_steps | INTEGER | default 15 |
| max_budget | FLOAT | nullable |
| is_active | BOOLEAN | default true (soft delete) |
| is_public | BOOLEAN | default false |
| total_runs | INTEGER | default 0, updated by worker |
| success_rate | FLOAT | default 0.0, updated by worker |
| created_at | TIMESTAMPTZ | |
| updated_at | TIMESTAMPTZ | |

### runs (`app/models/run.py`)
| Column | Type | Notes |
|--------|------|-------|
| id | UUID | PK |
| agent_id | FK → agents | CASCADE delete |
| user_id | FK → users | CASCADE delete |
| task | TEXT(10000) | |
| status | VARCHAR(20) | pending/running/success/error/timeout |
| result | TEXT | nullable, final output |
| error_message | TEXT(500) | nullable |
| steps | JSONB | array of step objects |
| total_tokens | INTEGER | nullable |
| total_cost | FLOAT | nullable (USD) |
| credits_used | INTEGER | nullable (1/3/15 depending on model) |
| model_used | VARCHAR(50) | nullable |
| duration_ms | INTEGER | nullable |
| started_at | TIMESTAMPTZ | nullable |
| completed_at | TIMESTAMPTZ | nullable |
| timeout_at | TIMESTAMPTZ | nullable |
| created_at | TIMESTAMPTZ | |

### credit_transactions (`app/models/credit_transaction.py`)
Credit ledger for audit trail.
| Column | Type | Notes |
|--------|------|-------|
| id | UUID | PK |
| user_id | FK → users | CASCADE delete |
| type | VARCHAR(20) | "deduction" (run usage) / "topup" (Stripe purchase) |
| amount | INTEGER | negative for deductions, positive for top-ups |
| balance_after | INTEGER | user's credit balance after this transaction |
| description | VARCHAR(500) | nullable, e.g. "Agent run: MyAgent (claude-sonnet-4-6)" |
| run_id | FK → runs | nullable, SET NULL on delete |
| reference_id | VARCHAR(255) | unique, nullable — Stripe session ID for idempotency |
| created_at | TIMESTAMPTZ | |

### agent_memories (`app/models/agent_memory.py`)
Long-term agent knowledge stored as text + ChromaDB embedding reference.
| Column | Type | Notes |
|--------|------|-------|
| id | UUID | PK |
| agent_id | FK → agents | CASCADE delete |
| run_id | FK → runs | nullable, SET NULL on delete |
| content | TEXT | task + result summary |
| memory_type | VARCHAR(20) | "run" |
| metadata | JSONB | nullable |
| embedding_id | VARCHAR(255) | nullable, ChromaDB vector ID |
| created_at | TIMESTAMPTZ | |

## Key Indexes
```sql
CREATE INDEX idx_agents_user_active ON agents(user_id) WHERE is_active = true;
CREATE INDEX idx_runs_agent ON runs(agent_id, created_at DESC);
CREATE INDEX idx_runs_status ON runs(status) WHERE status IN ('pending', 'running');
CREATE INDEX idx_credit_transactions_user ON credit_transactions(user_id);
```

## Rules
- All IDs are UUID strings with `default=lambda: str(uuid.uuid4())`
- All tables have `created_at TIMESTAMPTZ` with `server_default=func.now()`
- Use cursor-based pagination (NEVER offset) — exception: `/billing/transactions` uses offset
- Connection pool: `pool_pre_ping=True`
- Atomic credit operations use `WHERE credits >= cost` to prevent race conditions
- `reference_id` unique constraint on `credit_transactions` prevents double-crediting from Stripe webhooks

## Migration Commands
```bash
make migrate              # alembic upgrade head
make migrate-create msg="add column"  # alembic revision --autogenerate
make migrate-downgrade    # alembic downgrade -1
```
