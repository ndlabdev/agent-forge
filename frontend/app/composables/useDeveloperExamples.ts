import type { EndpointDef } from '~/types/ui'

// ── Static data hoisted outside composable to avoid re-creation per call ──

const ERROR_RESPONSES_EXAMPLE = `// 401 — Missing or invalid key
{ "detail": { "code": "INVALID_API_KEY", "message": "..." } }

// 403 — Insufficient scope
{ "detail": { "code": "INSUFFICIENT_SCOPE", "message": "..." } }

// 429 — Rate limited
{ "detail": { "code": "RATE_LIMITED", "message": "..." } }`

const AGENT_ENDPOINTS: EndpointDef[] = [
  {
    method: 'GET',
    path: '/agents',
    scope: 'agents:read',
    description: 'List your agents with cursor pagination. Filter with search, model, tool and space ("personal" or an organization id); sort=newest (default), recent (last run), name or runs',
    responseBody: `{
  "status": "success",
  "data": [
    {
      "id": "uuid",
      "name": "My Agent",
      "description": "...",
      "model_preference": "sonnet",
      "tools": ["web_search"],
      "total_runs": 42,
      "success_rate": 95.2,
      "last_run_at": "2026-10-25T...",
      "recent_failed": 1,
      "created_at": "2026-03-17T..."
    }
  ],
  "meta": { "next_cursor": "...", "total": 10 }
}`
  },
  {
    method: 'GET',
    path: '/agents/{id}',
    scope: 'agents:read',
    description: 'Get a single agent by ID. 410 AGENT_DELETED if it was deleted and you can restore it',
    responseBody: `{
  "status": "success",
  "data": {
    "id": "uuid",
    "name": "My Agent",
    "description": "...",
    "model_preference": "sonnet",
    "tools": ["web_search"],
    "max_steps": 10,
    "max_budget": 50,
    "created_at": "2026-03-17T..."
  }
}`
  },
  {
    method: 'POST',
    path: '/agents',
    scope: 'agents:write',
    description: 'Create a new agent',
    requestBody: `{
  "name": "Research Bot",
  "description": "Searches the web for info",
  "system_prompt": "You are a helpful research assistant.",
  "model_preference": "sonnet",
  "tools": ["web_search", "web_scrape"],
  "max_steps": 10
}`,
    responseBody: `{
  "status": "success",
  "data": { "id": "uuid", "name": "Research Bot", ... }
}`
  },
  {
    method: 'PUT',
    path: '/agents/{id}',
    scope: 'agents:write',
    description: 'Update an existing agent',
    requestBody: `{
  "name": "Updated Name",
  "tools": ["web_search"]
}`,
    responseBody: `{
  "status": "success",
  "data": { "id": "uuid", "name": "Updated Name", ... }
}`
  },
  {
    method: 'DELETE',
    path: '/agents/{id}',
    scope: 'agents:write',
    description: 'Delete an agent: it can be restored for 30 days (its schedules pause, its memory stays). Add ?now=true to delete it for good',
    responseBody: '204 No Content'
  },
  {
    method: 'GET',
    path: '/agents/deleted',
    scope: 'agents:read',
    description: 'Deleted agents you can still restore',
    responseBody: `{
  "status": "success",
  "data": [
    {
      "id": "uuid",
      "name": "My Agent",
      "deleted_at": "2026-10-25T...",
      "deleted_by": "you",
      "restorable_until": "2026-11-24T...",
      "schedules_paused": 1,
      "total_runs": 42
    }
  ]
}`
  },
  {
    method: 'POST',
    path: '/agents/{id}/restore',
    scope: 'agents:write',
    description: 'Restore a deleted agent; the schedules its deletion paused turn back on from now',
    responseBody: `{
  "status": "success",
  "data": {
    "id": "uuid",
    "name": "My Agent",
    ...,
    "restored": { "schedules_resumed": 1, "prompt_missing": false }
  }
}`
  },
  {
    method: 'POST',
    path: '/agents/{id}/purge',
    scope: 'agents:write',
    description: 'Delete a deleted agent for good: its memory is removed and it can\'t be restored',
    responseBody: '204 No Content'
  },
  {
    method: 'POST',
    path: '/agents/{id}/duplicate',
    scope: 'agents:write',
    description: 'Copy an agent\'s settings and knowledge bases (not its memory, runs, schedules, webhooks, widget or sharing)',
    responseBody: `{
  "status": "success",
  "data": { "id": "uuid", "name": "My Agent (copy)", ... }
}`
  },
  {
    method: 'GET',
    path: '/agents/{id}/overview',
    scope: 'agents:read',
    description: 'What an agent has and how it\'s doing (for those who manage it)',
    responseBody: `{
  "status": "success",
  "data": {
    "model_preference": "sonnet",
    "tools": 2,
    "steps": 0,
    "knowledge_bases": 1,
    "schedules": { "active": 1, "paused": 0 },
    "webhooks": 0,
    "widget_on": false,
    "members": 0,
    "published": false,
    "step_of": [],
    "runs_7d": { "total": 12, "failed": 1 },
    "last_run_at": "2026-10-25T...",
    "recent_errors": [{ "run_id": "uuid", "at": "2026-10-24T...", "message": "..." }],
    "last_eval": null
  }
}`
  }
]

const RUN_ENDPOINTS: EndpointDef[] = [
  {
    method: 'POST',
    path: '/agents/{id}/run',
    scope: 'runs:create',
    description: 'Trigger a new agent run',
    requestBody: `{
  "task": "Search for the latest AI news and summarize the top 5 stories"
}`,
    responseBody: `{
  "status": "success",
  "data": {
    "id": "uuid",
    "agent_id": "uuid",
    "task": "Search for...",
    "status": "pending",
    "created_at": "2026-03-17T..."
  }
}`
  },
  {
    method: 'GET',
    path: '/runs',
    scope: 'runs:read',
    description: 'List runs with filters and cursor pagination',
    responseBody: `{
  "status": "success",
  "data": [
    {
      "id": "uuid",
      "agent_id": "uuid",
      "agent_name": "My Agent",
      "task": "...",
      "status": "success",
      "model_used": "sonnet",
      "tokens_used": 1250,
      "credits_used": 3,
      "created_at": "2026-03-17T..."
    }
  ],
  "meta": { "next_cursor": "...", "total": 42 }
}`
  },
  {
    method: 'GET',
    path: '/runs/{id}',
    scope: 'runs:read',
    description: 'Get full run details including steps and output',
    responseBody: `{
  "status": "success",
  "data": {
    "id": "uuid",
    "agent_id": "uuid",
    "task": "...",
    "status": "success",
    "output": "Here are the top 5 AI stories...",
    "steps": [...],
    "model_used": "sonnet",
    "tokens_used": 1250,
    "credits_used": 3,
    "started_at": "...",
    "finished_at": "..."
  }
}`
  },
  {
    method: 'POST',
    path: '/agents/{id}/run/upload',
    scope: 'runs:create',
    description: 'Trigger a run with file attachments (multipart/form-data). Per-tier image limits: free 1×5MB, pro 5×10MB, business 10×20MB.',
    requestBody: `# Multipart form fields:
#   task: string
#   debug: boolean (optional)
#   files: File[] (PDF, TXT, CSV, MD, PNG, JPEG, WebP)`,
    responseBody: `{
  "status": "success",
  "data": { "id": "uuid", "status": "pending", "attachments": [...] }
}`
  },
  {
    method: 'POST',
    path: '/runs/{id}/rerun',
    scope: 'runs:create',
    description: 'Re-run a failed or timed-out run, copying its attachments. Re-validates tier image limits.',
    responseBody: `{
  "status": "success",
  "data": { "id": "uuid-new", "status": "pending", ... }
}`
  },
  {
    method: 'GET',
    path: '/runs/{id}/trace',
    scope: 'runs:read',
    description: 'Get the debug trace for a run started with debug=true. Returns step-by-step system prompts, message counts, last user message, and raw LLM responses. Secret values are redacted.',
    responseBody: `{
  "status": "success",
  "data": {
    "run_id": "uuid",
    "debug_mode": true,
    "status": "success",
    "total_tokens": 1250,
    "steps": [
      {
        "step": 1,
        "model": "claude-sonnet-5-5",
        "debug": {
          "system_prompt": "...",
          "messages_count": 1,
          "last_user_message": "...",
          "raw_response_text": "..."
        }
      }
    ]
  }
}`
  },
  {
    method: 'POST',
    path: '/runs/{id}/cancel',
    scope: 'runs:create',
    description: 'Cancel a pending or running run.',
    responseBody: `{ "status": "success", "data": { "id": "uuid", "status": "cancelled" } }`
  }
]

const CHAT_ENDPOINTS: EndpointDef[] = [
  {
    method: 'POST',
    path: '/agents/{id}/chat/sessions',
    scope: 'chat:create',
    description: 'Create a new chat session for multi-turn conversation. Auto-titled from the first user message if no title is supplied.',
    requestBody: `{ "title": "Trip planning" }`,
    responseBody: `{
  "status": "success",
  "data": {
    "id": "uuid",
    "agent_id": "uuid",
    "title": "Trip planning",
    "message_count": 0,
    "created_at": "2026-05-12T..."
  }
}`
  },
  {
    method: 'GET',
    path: '/agents/{id}/chat/sessions',
    scope: 'chat:read',
    description: 'List chat sessions for an agent with cursor pagination.',
    responseBody: `{
  "status": "success",
  "data": [{ "id": "uuid", "title": "...", "message_count": 6, "last_message_at": "..." }],
  "next_cursor": "2026-05-12T10:00:00+00:00"
}`
  },
  {
    method: 'GET',
    path: '/chat/sessions/{id}',
    scope: 'chat:read',
    description: 'Get a chat session with its message history (oldest first, last 50 by default).',
    responseBody: `{
  "status": "success",
  "data": {
    "id": "uuid",
    "title": "Trip planning",
    "messages": [
      { "sequence": 1, "role": "user", "content": "Help me plan a trip", "created_at": "..." },
      { "sequence": 2, "role": "assistant", "content": "Sure!", "run_id": "uuid", "tokens": 24 }
    ]
  }
}`
  },
  {
    method: 'PATCH',
    path: '/chat/sessions/{id}',
    scope: 'chat:update',
    description: 'Rename a chat session.',
    requestBody: `{ "title": "Renamed conversation" }`,
    responseBody: `{ "status": "success", "data": { "id": "uuid", "title": "Renamed conversation" } }`
  },
  {
    method: 'DELETE',
    path: '/chat/sessions/{id}',
    scope: 'chat:delete',
    description: 'Delete a session and all its messages (cascade).',
    responseBody: `{ "status": "success", "data": { "id": "uuid" } }`
  },
  {
    method: 'POST',
    path: '/chat/sessions/{id}/messages',
    scope: 'runs:create',
    description: 'Send a user message. Creates a Run with full conversation history (up to ~30K tokens) and returns a pending assistant placeholder. Stream the response over the WebSocket below.',
    requestBody: `{ "content": "What's the weather in Tokyo?" }`,
    responseBody: `{
  "status": "success",
  "data": {
    "user_message": { "id": "uuid", "sequence": 1, "role": "user", "content": "..." },
    "assistant_message": { "id": "uuid", "sequence": 2, "role": "assistant", "content": "" },
    "run_id": "uuid"
  }
}`
  },
  {
    method: 'POST',
    path: '/chat/sessions/{id}/messages/upload',
    scope: 'runs:create',
    description: 'Send a message with file attachments (multipart/form-data). Same tier image limits as /run/upload.',
    requestBody: `# Multipart fields:
#   content: string
#   files: File[]`,
    responseBody: `(same shape as /chat/sessions/{id}/messages)`
  },
  {
    method: 'GET',
    path: '/chat/sessions/{id}/messages',
    scope: 'chat:read',
    description: 'Cursor-paginate messages within a session (newest-first; use before_sequence to page back).',
    responseBody: `{
  "status": "success",
  "data": [...],
  "next_before_sequence": 24
}`
  },
  {
    method: 'WebSocket',
    path: '/chat/sessions/{session_id}/ws/{run_id}',
    scope: '— (JWT only)',
    description: 'Stream the assistant response for a chat run. Pass the JWT as Sec-WebSocket-Protocol "bearer.<JWT>". Events: text_delta, step_start, tool_call, tool_result, approval_needed, done.',
    responseBody: `{ "event": "text_delta", "data": { "chunk": "Hello" } }
{ "event": "done", "data": { "status": "success", "result": "..." } }`
  }
]

const BATCH_ENDPOINTS: EndpointDef[] = [
  {
    method: 'POST',
    path: '/agents/{id}/batch-runs',
    scope: '— (JWT only)',
    description: 'Start a batch: one run per task. Send either a list of tasks, or a table (template + columns + rows — {{column}} is filled in per row). Up to 500 tasks; "concurrency" tasks run at once (default 3; at most 5 on Pro, 10 on Business). Two open batches per account. Refused for an agent that waits for a person\'s approval. Pro+ only.',
    requestBody: `{
  "template": "Write a description of {{name}}, priced at {{price}}.",
  "columns": ["name", "price"],
  "rows": [["Lamp", "12"], ["Desk", "140"]],
  "concurrency": 3
}`,
    responseBody: `{
  "status": "success",
  "data": { "id": "uuid", "status": "pending", "total_count": 2, "completed_count": 0, "failed_count": 0,
            "cancelled_count": 0, "concurrency": 3, "columns": ["name", "price"] }
}`
  },
  {
    method: 'POST',
    path: '/agents/{id}/batch-runs/estimate',
    scope: '— (JWT only)',
    description: 'What a batch of this many tasks would cost. For an agent with steps, a task costs what its steps cost.',
    requestBody: `{ "count": 120 }`,
    responseBody: `{ "status": "success", "data": { "total_tasks": 120, "credit_cost_per_task": 1, "total_credits": 120, "model": "gemini-3.5-flash-lite", "has_byok": false } }`
  },
  {
    method: 'GET',
    path: '/batch-runs/{id}',
    scope: '— (JWT only)',
    description: 'The batch and its counters (small — poll this while it runs). Status: pending, running, completed, cancelled, or stopped (ended early with tasks left; see stop_reason).',
    responseBody: `{
  "status": "success",
  "data": { "id": "uuid", "status": "running", "total_count": 120, "completed_count": 40, "failed_count": 1,
            "cancelled_count": 0, "stop_reason": null }
}`
  },
  {
    method: 'GET',
    path: '/batch-runs/{id}/items',
    scope: '— (JWT only)',
    description: 'Its tasks, a page at a time: ?after=<position>&limit=100&status=success|error|timeout|running|pending|cancelled. Each result is a 300-character preview; the run has the whole of it.',
    responseBody: `{
  "status": "success",
  "data": [{ "position": 0, "task": "...", "data": { "name": "Lamp", "price": "12" }, "run_id": "uuid",
             "status": "success", "result": "...", "error": null, "attempt": 0 }],
  "meta": { "next_after": 99 }
}`
  },
  {
    method: 'POST',
    path: '/batch-runs/{id}/cancel',
    scope: '— (JWT only)',
    description: 'Cancel the tasks that have not started. Tasks already running finish and are counted.',
    responseBody: `{ "status": "success", "data": { "status": "cancelled", "cancelled_count": 5 } }`
  },
  {
    method: 'POST',
    path: '/batch-runs/{id}/resume',
    scope: '— (JWT only)',
    description: 'Continue a stopped batch (for example after adding credits): it runs the tasks it still has pending.',
    responseBody: `{ "status": "success", "data": { "status": "running", "stop_reason": null } }`
  },
  {
    method: 'POST',
    path: '/batch-runs/{id}/retry',
    scope: '— (JWT only)',
    description: 'Run the failed and timed-out tasks of a finished batch again. Each is a new run, charged like any other.',
    responseBody: `{ "status": "success", "data": { "status": "running", "failed_count": 0 } }`
  },
  {
    method: 'GET',
    path: '/batch-runs/{id}/export',
    scope: '— (JWT only)',
    description: 'Download the results: ?format=csv (the table\'s columns, then status, result, one column per field of the agent\'s output schema, error) or ?format=json. Cells a spreadsheet would run as a formula are written as text.',
    responseBody: `product,audience,status,result,error
Lamp,students,success,"A bright idea for late nights.",`
  },
  {
    method: 'DELETE',
    path: '/batch-runs/{id}',
    scope: '— (JWT only)',
    description: 'Delete a batch that is no longer running, with its tasks and rows. The runs it made stay in the run history.',
    responseBody: `204 No Content`
  }
]

const SECRET_ENDPOINTS: EndpointDef[] = [
  {
    method: 'GET',
    path: '/secrets',
    scope: '— (JWT only)',
    description: 'List your active secrets. Values are NEVER returned — only metadata.',
    responseBody: `{
  "status": "success",
  "data": [
    {
      "id": "uuid",
      "name": "STRIPE_KEY",
      "description": "Stripe live key",
      "is_active": true,
      "created_at": "2026-05-12T..."
    }
  ]
}`
  },
  {
    method: 'POST',
    path: '/secrets',
    scope: '— (JWT only)',
    description: 'Create an encrypted secret usable as {{NAME}} in custom-tool URL/headers/body. Rate-limited 30/hr.',
    requestBody: `{
  "name": "STRIPE_KEY",
  "value": "sk_live_...",
  "description": "Stripe live key"
}`,
    responseBody: `{
  "status": "success",
  "data": {
    "id": "uuid",
    "name": "STRIPE_KEY"
  }
}`
  },
  {
    method: 'PATCH',
    path: '/secrets/{id}',
    scope: '— (JWT only)',
    description: 'Update a secret value or description.',
    requestBody: `{ "value": "sk_live_new_..." }`,
    responseBody: `{
  "status": "success",
  "data": {
    "id": "uuid",
    "name": "STRIPE_KEY"
  }
}`
  },
  {
    method: 'POST',
    path: '/secrets/{id}/toggle',
    scope: '— (JWT only)',
    description: 'Activate/deactivate a secret without deleting it.',
    responseBody: `{
  "status": "success",
  "data": {
    "id": "uuid",
    "is_active": false
  }
}`
  },
  {
    method: 'DELETE',
    path: '/secrets/{id}',
    scope: '— (JWT only)',
    description: 'Permanently delete a secret.',
    responseBody: `204 No Content`
  }
]

const APPROVAL_ENDPOINTS: EndpointDef[] = [
  {
    method: 'GET',
    path: '/approvals',
    scope: '— (JWT only)',
    description: 'List approval requests filtered by status (pending/approved/rejected/expired/all).',
    responseBody: `{
  "status": "success",
  "data": [{
    "id": "uuid",
    "run_id": "uuid",
    "tool_name": "email_send",
    "tool_input": { "to": "...", "subject": "..." },
    "status": "pending",
    "timeout_seconds": 300,
    "created_at": "..."
  }]
}`
  },
  {
    method: 'GET',
    path: '/approvals/count',
    scope: '— (JWT only)',
    description: 'Count pending approvals (cheap, for UI badges).',
    responseBody: `{ "status": "success", "data": { "count": 3 } }`
  },
  {
    method: 'POST',
    path: '/approvals/{id}/decide',
    scope: '— (JWT only)',
    description: 'Approve or reject a pending tool execution. The engine resumes immediately via Redis pub/sub.',
    requestBody: `{ "action": "approve" }`,
    responseBody: `{ "status": "success", "data": { "id": "uuid", "status": "approved" } }`
  }
]

const STREAMING_ENDPOINTS: EndpointDef[] = [
  {
    method: 'WebSocket',
    path: '/runs/{id}/ws',
    scope: '— (JWT only)',
    description: 'Stream a run\'s output in real time. Connect with Sec-WebSocket-Protocol "bearer.<JWT>". Events: status_change, step_start, text_delta, tool_call, tool_result, approval_needed, done. Server auto-closes on done event or after engine timeout.',
    responseBody: `{ "event": "step_start", "data": { "step": 1, "model": "sonnet" } }
{ "event": "text_delta", "data": { "step": 1, "chunk": "Once upon" } }
{ "event": "text_delta", "data": { "step": 1, "chunk": " a time" } }
{ "event": "done", "data": { "status": "success", "result": "..." } }`
  }
]

const KB_ENDPOINTS: EndpointDef[] = [
  {
    method: 'GET',
    path: '/knowledge-bases',
    scope: 'kb:read',
    description: 'List knowledge bases (search, sort). total_documents counts ready documents; the others are counted apart',
    responseBody: `{
  "status": "success",
  "data": [{
    "id": "uuid", "name": "Product Docs", "scope": "personal",
    "total_documents": 12, "documents_processing": 1, "documents_failed": 0,
    "used_by": 2, "total_size_bytes": 1048576
  }],
  "meta": { "total": 3, "next_cursor": null }
}`
  },
  {
    method: 'POST',
    path: '/knowledge-bases',
    scope: 'kb:write',
    description: 'Create a knowledge base (yours; share_with_org: your organization\'s — its owner or an admin)',
    requestBody: `{ "name": "Product Docs", "description": "Help articles and policies" }`,
    responseBody: `{ "status": "success", "data": { "id": "uuid", "name": "Product Docs", ... } }`
  },
  {
    method: 'POST',
    path: '/knowledge-bases/{id}/documents',
    scope: 'kb:write',
    description: 'Upload a document (multipart/form-data, field "file"): PDF, DOCX, HTML, Markdown, text or CSV, up to 10 MB. It is processed in the background — poll the documents list',
    responseBody: `{ "status": "success", "data": { "id": "uuid", "filename": "guide.pdf", "status": "pending" } }`
  },
  {
    method: 'GET',
    path: '/knowledge-bases/{id}/documents',
    scope: 'kb:read',
    description: 'List documents. A failed one has an error_code (file_missing, temporary, too_long, unreadable, no_text, encoding, failed); stuck: pending or processing with no worker left on it',
    responseBody: `{
  "status": "success",
  "data": [{
    "id": "uuid", "filename": "guide.pdf", "status": "ready", "chunk_count": 14,
    "size_bytes": 102400, "error_code": null, "stuck": false
  }]
}`
  },
  {
    method: 'POST',
    path: '/knowledge-bases/{id}/search',
    scope: 'kb:read',
    description: 'Search it as an agent would: hybrid search, rerank and the relevance cutoff — no answer is written. left_out: the passages the cutoff dropped. 20 per minute',
    requestBody: `{ "query": "How do I export my notes?", "top_k": 5 }`,
    responseBody: `{
  "status": "success",
  "data": {
    "query": "How do I export my notes?",
    "results": [{
      "doc_id": "uuid", "filename": "help-center.md", "index": 2,
      "content": "You can export all your notes at any time…",
      "context": "Section: Export your notes. …",
      "relevance": 1.0, "distance": 0.2331, "keyword_hit": true, "named": false
    }],
    "left_out": [{ "doc_id": "uuid", "index": 5, "relevance": 0.0, ... }],
    "candidates": 6, "rerank": "ok", "latency_ms": 840
  }
}`
  },
  {
    method: 'GET',
    path: '/knowledge-bases/{id}/documents/{doc_id}/chunks?offset=0&limit=50&q=',
    scope: 'kb:read',
    description: 'A document\'s passages in order (limit ≤ 100; q: only those containing it), each with the context written for it',
    responseBody: `{
  "status": "success",
  "data": {
    "document": { "id": "uuid", "filename": "guide.pdf", ... },
    "embedding_models": ["google/gemini-embedding-2@1536"],
    "with_context": 14, "total": 14,
    "items": [{ "index": 0, "content": "…", "context": "Section: Refund policy. …" }]
  }
}`
  },
  {
    method: 'POST',
    path: '/knowledge-bases/{id}/documents/{doc_id}/reprocess',
    scope: 'kb:write',
    description: 'Process a document again from its stored file. 409 FILE_MISSING: upload it again (PUT); 409 DOCUMENT_BUSY: still being processed',
    responseBody: `{ "status": "success", "data": { "id": "uuid", "status": "pending" } }`
  },
  {
    method: 'PUT',
    path: '/knowledge-bases/{id}/documents/{doc_id}',
    scope: 'kb:write',
    description: 'Replace a document\'s file (multipart/form-data, field "file"). It keeps its id, so cited sources still point at it; its old passages are searched until the new ones are ready',
    responseBody: `{ "status": "success", "data": { "id": "uuid", "filename": "guide-v2.pdf", "status": "pending" } }`
  },
  {
    method: 'GET',
    path: '/knowledge-bases/{id}/agents',
    scope: 'kb:read',
    description: 'The agents that use it: by name those you may use, the rest a count',
    responseBody: `{ "status": "success", "data": { "agents": [{ "id": "uuid", "name": "Support bot" }], "others": 1 } }`
  },
  {
    method: 'DELETE',
    path: '/knowledge-bases/{id}?detach=true',
    scope: 'kb:write',
    description: 'Delete it. Used by agents: 409 KB_IN_USE (with their names) unless detach=true takes it off them first — their managers are told',
    responseBody: '204 No Content'
  }
]

const SCHEDULE_ENDPOINTS: EndpointDef[] = [
  {
    method: 'GET',
    path: '/agents/{id}/schedules',
    scope: 'schedules:read',
    description: 'List schedules for an agent',
    responseBody: `{
  "status": "success",
  "data": [{ "id": "uuid", "cron_expression": "0 9 * * 1-5", "timezone": "America/New_York" }],
  "meta": { "total": 2 }
}`
  },
  {
    method: 'POST',
    path: '/agents/{id}/schedules',
    scope: 'schedules:write',
    description: 'Create a schedule for an agent',
    requestBody: `{
  "cron_expression": "0 9 * * 1-5",
  "task_description": "Daily morning briefing",
  "timezone": "America/New_York"
}`,
    responseBody: `{ "status": "success", "data": { "id": "uuid", "next_run_at": "..." } }`
  },
  {
    method: 'DELETE',
    path: '/agents/{id}/schedules/{schedule_id}',
    scope: 'schedules:write',
    description: 'Delete a schedule',
    responseBody: '204 No Content'
  }
]

export function useDeveloperExamples() {
  // Resolve URL at setup time — origin does not change during component lifecycle
  const origin = useRequestURL().origin
  const baseUrl = computed(() => `${origin}/api/v1`)

  const curlExample = computed(() => `curl -H "X-API-Key: af_live_..." \\
  ${baseUrl.value}/agents`)

  const pythonExample = computed(() => `import requests

API_KEY = "af_live_..."
BASE = "${baseUrl.value}"
headers = {"X-API-Key": API_KEY}

# List agents
agents = requests.get(f"{BASE}/agents", headers=headers).json()

# Trigger a run
run = requests.post(
    f"{BASE}/agents/{'{agent_id}'}/run",
    headers=headers,
    json={"task": "Summarize today's tech news"}
).json()`)

  const jsExample = computed(() => `const API_KEY = "af_live_...";
const BASE = "${baseUrl.value}";
const headers = { "X-API-Key": API_KEY };

// List agents
const agents = await fetch(\`\${BASE}/agents\`, { headers }).then(r => r.json());

// Trigger a run
const run = await fetch(\`\${BASE}/agents/\${agentId}/run\`, {
  method: "POST",
  headers: { ...headers, "Content-Type": "application/json" },
  body: JSON.stringify({ task: "Summarize today's tech news" })
}).then(r => r.json());`)

  return {
    baseUrl,
    curlExample,
    pythonExample,
    jsExample,
    errorResponsesExample: ERROR_RESPONSES_EXAMPLE,
    agentEndpoints: AGENT_ENDPOINTS,
    runEndpoints: RUN_ENDPOINTS,
    chatEndpoints: CHAT_ENDPOINTS,
    batchEndpoints: BATCH_ENDPOINTS,
    kbEndpoints: KB_ENDPOINTS,
    scheduleEndpoints: SCHEDULE_ENDPOINTS,
    secretEndpoints: SECRET_ENDPOINTS,
    approvalEndpoints: APPROVAL_ENDPOINTS,
    streamingEndpoints: STREAMING_ENDPOINTS
  }
}
