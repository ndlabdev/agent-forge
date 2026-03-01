---
name: agent-engine
description: Agent engine architecture, core loop, LLM routing, memory system, and tool framework for AgentForge. Use when building the agent engine, implementing tools, working with LLM APIs, or designing agent execution flow.
---

# AgentForge — Agent Engine

## Core Loop
```
Plan → Execute → Observe → Evaluate → Repeat
```

1. User sends task → create Run record (status: pending)
2. Celery worker picks up task (status: running)
3. Agent plans (LLM decomposes task into steps)
4. Execute each step (call tools)
5. Observe result of each step
6. Evaluate: need to replan? If yes → back to step 3
7. Repeat until done or timeout
8. Summarize result (status: success/error/timeout)

## Limits
- MAX_STEPS = 15
- MAX_RETRIES = 2 per step
- TIMEOUT_SECONDS = 120 per run
- MAX_TOOL_CALLS = 20 per run
- MAX_OUTPUT_SIZE = 50KB per tool result

## LLM Smart Router

### Models & Credit Costs
| Model | ID | Credit Cost | Use Case |
|-------|-------|-------------|----------|
| Claude Haiku 4.5 | `claude-haiku-4-5-20251001` | 1 credit | Quick tasks, simple queries |
| Claude Sonnet 4.6 | `claude-sonnet-4-6` | 3 credits | Most tasks, good balance |
| Claude Opus 4.6 | `claude-opus-4-6` | 15 credits | Complex analysis, research |

### Routing Logic (`app/core/llm_router.py`)
- `agent.model_preference != "auto"` → use specified model directly
- Free tier → always Haiku
- Paid tiers + simple task → Haiku
- Paid tiers + complex task → Sonnet
- Business tier + complex task → Opus
- Complexity heuristic: keyword matching (`analyze`, `research`, `compare`, etc.) + task length > 500 chars

### Credit Deduction (`app/workers/tasks.py`)
- Model determined BEFORE deduction: `select_model(tier, preference, task)`
- Credit cost looked up: `get_credit_cost(model)` → 1, 3, or 15
- Atomic deduction: `WHERE credits >= cost` prevents race conditions
- Audit trail: `CreditTransaction(type="deduction", amount=-cost, reference_id=run_id)`

### Concurrent Limits (`app/core/llm_router.py`)
| Tier | Max Concurrent Runs |
|------|---------------------|
| free | 3 |
| pro | 10 |
| business | 100 (effectively unlimited) |

### LLM Caching
- Redis cache with TTL 1 hour
- Cache key: SHA256 of model + system_prompt + messages + tools
- Cache hit → skip API call, return cached response

## Memory System
- Short-term: Redis (per-run context)
- Long-term: ChromaDB vectors (per-agent knowledge)
- Working: in-memory dict (temp variables during task)
- After successful run: task + result stored as embedding in ChromaDB + record in `agent_memories` table

## Built-in Tools (all implemented)
| Tool | Description | Key Details |
|------|-------------|-------------|
| `web_search` | DuckDuckGo search | via ddgs package, no API key needed |
| `web_scrape` | Extract content from URLs | httpx + BeautifulSoup lxml, SSRF-protected |
| `http_request` | Call external APIs | GET/POST/PUT/PATCH/DELETE, SSRF-protected |
| `email_send` | Send emails | via Resend API (RESEND_API_KEY env var) |
| `file_create` | Create files | text, markdown, CSV output |

## Tool Security
- Timeout: 30s per tool call, output capped at 50KB
- SSRF protection: resolves hostname, blocks private/reserved IP ranges (`app/tools/_ssrf.py`)
- Whitelist: `agent.tools` JSONB array controls which tools are available per agent
- Tool base class catches all exceptions — never crashes the engine
