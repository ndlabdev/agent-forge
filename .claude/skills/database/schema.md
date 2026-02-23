# Database Schema Reference

## users
| Column | Type | Constraint |
|--------|------|-----------|
| id | UUID | PK, gen_random_uuid() |
| email | VARCHAR(255) | UNIQUE, NOT NULL |
| password_hash | VARCHAR(255) | NOT NULL |
| name | VARCHAR(100) | |
| tier | VARCHAR(20) | DEFAULT 'free' |
| credits | INTEGER | DEFAULT 50 |
| is_verified | BOOLEAN | DEFAULT FALSE |
| is_active | BOOLEAN | DEFAULT TRUE |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |
| updated_at | TIMESTAMPTZ | DEFAULT NOW() |

## user_api_keys
| Column | Type | Constraint |
|--------|------|-----------|
| id | UUID | PK |
| user_id | UUID | FK → users CASCADE |
| provider | VARCHAR(50) | NOT NULL |
| encrypted_key | TEXT | NOT NULL |
| is_active | BOOLEAN | DEFAULT TRUE |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |

## agents
| Column | Type | Constraint |
|--------|------|-----------|
| id | UUID | PK |
| user_id | UUID | FK → users CASCADE |
| name | VARCHAR(200) | NOT NULL |
| description | TEXT | |
| system_prompt | TEXT | NOT NULL |
| model_preference | VARCHAR(50) | DEFAULT 'auto' |
| tools | JSONB | DEFAULT '[]' |
| max_steps | INTEGER | DEFAULT 10 |
| max_budget | DECIMAL(10,4) | DEFAULT 0.50 |
| is_active | BOOLEAN | DEFAULT TRUE |
| is_public | BOOLEAN | DEFAULT FALSE |
| total_runs | INTEGER | DEFAULT 0 |
| success_rate | DECIMAL(5,2) | DEFAULT 0 |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |
| updated_at | TIMESTAMPTZ | DEFAULT NOW() |

## runs
| Column | Type | Constraint |
|--------|------|-----------|
| id | UUID | PK |
| agent_id | UUID | FK → agents CASCADE |
| user_id | UUID | FK → users |
| task | TEXT | NOT NULL |
| status | VARCHAR(20) | DEFAULT 'pending' |
| result | TEXT | |
| error_message | TEXT | |
| steps | JSONB | DEFAULT '[]' |
| total_tokens | INTEGER | DEFAULT 0 |
| total_cost | DECIMAL(10,6) | DEFAULT 0 |
| credits_used | INTEGER | DEFAULT 0 |
| model_used | VARCHAR(50) | |
| duration_ms | INTEGER | |
| started_at | TIMESTAMPTZ | |
| completed_at | TIMESTAMPTZ | |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |

## credit_transactions
| Column | Type | Constraint |
|--------|------|-----------|
| id | UUID | PK |
| user_id | UUID | FK → users CASCADE |
| type | VARCHAR(20) | NOT NULL |
| amount | INTEGER | NOT NULL |
| balance_after | INTEGER | NOT NULL |
| description | VARCHAR(500) | |
| run_id | UUID | FK → runs, nullable |
| stripe_payment_id | VARCHAR(255) | nullable |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |

## agent_memories
| Column | Type | Constraint |
|--------|------|-----------|
| id | UUID | PK |
| agent_id | UUID | FK → agents CASCADE |
| content | TEXT | NOT NULL |
| metadata | JSONB | DEFAULT '{}' |
| embedding_id | VARCHAR(255) | |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |
