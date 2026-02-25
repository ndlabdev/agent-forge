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
| Complexity | Model | Cost/1M tokens (in/out) |
|-----------|-------|--------------------------|
| Simple | Claude Haiku 4.5 | $0.80 / $4.00 |
| Complex | Claude Sonnet 4.6 | $3.00 / $15.00 |

- Free tier → Haiku only
- Paid tier → Haiku for simple tasks, Sonnet for complex (keyword + length heuristic)
- agent.model_preference can override routing ("auto" = use router)
- Cache LLM responses in Redis (TTL 1h) — planned Phase 2

## Memory System
- Short-term: Redis (per-run context)
- Long-term: ChromaDB vectors (per-agent knowledge)
- Working: in-memory dict (temp variables during task)

## Built-in Tools
### Implemented (Phase 1)
1. **web_search** — DuckDuckGo (duckduckgo-search, free, no API key)
2. **web_scrape** — httpx + BeautifulSoup lxml, SSRF-protected
3. **http_request** — GET/POST/PUT/PATCH/DELETE, SSRF-protected

### Planned (Phase 2)
4. **email_send** — Resend API
5. **file_create** — text, markdown, CSV

## Tool Security
- Timeout: 30s per tool call, output capped at 50KB
- SSRF protection: resolves hostname, blocks private/reserved IP ranges
- Whitelist: agent.tools controls which tools are available
- Tool base class catches all exceptions — never crashes the engine
