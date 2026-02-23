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
| Complexity | Model | Cost/run |
|-----------|-------|----------|
| Simple | GPT-4o-mini | $0.002 |
| Medium | Claude Haiku | $0.015 |
| Complex | Claude Sonnet | $0.046 |

- Free tier → cheapest model only
- BYOK → user's own API key, $0 cost for platform
- Cache LLM responses in Redis (TTL 1 hour)

## Memory System
- Short-term: Redis (per-run context)
- Long-term: ChromaDB vectors (per-agent knowledge)
- Working: in-memory dict (temp variables during task)

## Built-in Tools (first 5)
1. **web_search** — Serper API / DuckDuckGo
2. **web_scrape** — httpx + BeautifulSoup
3. **email_send** — Resend API
4. **file_create** — text, markdown, CSV
5. **http_request** — call external APIs

## Tool Security
- Each tool runs in sandbox
- Whitelist allowed tools per agent
- User confirmation for destructive actions (email, delete)
- Rate limit + timeout per tool call
- Audit log all tool executions
