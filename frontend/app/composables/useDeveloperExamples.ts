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
    description: 'List all your agents with cursor pagination',
    responseBody: `{
  "status": "success",
  "data": [
    {
      "id": "uuid",
      "name": "My Agent",
      "description": "...",
      "model_preference": "sonnet",
      "tools": ["web_search"],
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
    description: 'Get a single agent by ID',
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
    description: 'Delete an agent (soft delete)',
    responseBody: '204 No Content'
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
    scope: 'runs:create',
    description: 'Submit a batch of tasks to an agent (max 500 tasks, max concurrency 20). Pro+ only.',
    requestBody: `{
  "tasks": ["Task 1", "Task 2", "Task 3"],
  "concurrency": 4
}`,
    responseBody: `{
  "status": "success",
  "data": { "id": "uuid", "status": "pending", "total": 3, "completed": 0, "failed": 0 }
}`
  },
  {
    method: 'POST',
    path: '/agents/{id}/batch-runs/estimate',
    scope: 'runs:create',
    description: 'Estimate credit cost before starting a batch.',
    requestBody: `{ "tasks": ["...", "..."] }`,
    responseBody: `{ "status": "success", "data": { "credits_required": 12, "model": "gemini-3.5-flash-lite" } }`
  },
  {
    method: 'GET',
    path: '/batch-runs/{id}',
    scope: 'runs:read',
    description: 'Batch detail with per-item results.',
    responseBody: `{
  "status": "success",
  "data": {
    "id": "uuid",
    "status": "running",
    "total": 3,
    "completed": 2,
    "items": [{ "position": 0, "task": "...", "run_id": "uuid", "status": "success" }]
  }
}`
  },
  {
    method: 'POST',
    path: '/batch-runs/{id}/cancel',
    scope: 'runs:create',
    description: 'Cancel pending items in a batch (already-running items finish).',
    responseBody: `{ "status": "success", "data": { "cancelled_count": 5 } }`
  },
  {
    method: 'GET',
    path: '/batch-runs/{id}/export',
    scope: 'runs:read',
    description: 'Export batch results as JSON (one object per item).',
    responseBody: `[{ "task": "...", "status": "success", "result": "...", "tokens": 120 }, ...]`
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
  },
  {
    method: 'WebSocket',
    path: '/workflow-runs/{id}/ws',
    scope: '— (JWT only)',
    description: 'Stream a workflow run, including per-step events.',
    responseBody: `{ "event": "step_start", "data": { "step": 1, "agent_id": "uuid" } }
{ "event": "step_done", "data": { "step": 1, "status": "success" } }
{ "event": "done", "data": { "status": "success" } }`
  }
]

const WORKFLOW_ENDPOINTS: EndpointDef[] = [
  {
    method: 'GET',
    path: '/workflows',
    scope: 'workflows:read',
    description: 'List all your workflows with cursor pagination',
    responseBody: `{
  "status": "success",
  "data": [{ "id": "uuid", "name": "My Workflow", "steps": [...] }],
  "meta": { "next_cursor": "...", "total": 5 }
}`
  },
  {
    method: 'POST',
    path: '/workflows',
    scope: 'workflows:write',
    description: 'Create a new workflow',
    requestBody: `{
  "name": "Research Pipeline",
  "steps": [
    { "step_type": "agent", "agent_id": "uuid", "label": "Research" },
    { "step_type": "agent", "agent_id": "uuid", "label": "Summarize" }
  ]
}`,
    responseBody: `{ "status": "success", "data": { "id": "uuid", ... } }`
  },
  {
    method: 'POST',
    path: '/workflows/{id}/run',
    scope: 'workflows:run',
    description: 'Start a workflow run',
    requestBody: `{ "input": "Research AI trends for 2026" }`,
    responseBody: `{
  "status": "success",
  "data": { "id": "uuid", "status": "running", "total_steps": 2 }
}`
  },
  {
    method: 'GET',
    path: '/workflows/{id}/runs',
    scope: 'workflows:read',
    description: 'List runs for a workflow',
    responseBody: `{
  "status": "success",
  "data": [{ "id": "uuid", "status": "completed", ... }],
  "meta": { "next_cursor": "...", "total": 10 }
}`
  }
]

const KB_ENDPOINTS: EndpointDef[] = [
  {
    method: 'GET',
    path: '/knowledge-bases',
    scope: 'kb:read',
    description: 'List knowledge bases with search and filters',
    responseBody: `{
  "status": "success",
  "data": [{ "id": "uuid", "name": "Product Docs", "total_documents": 12 }],
  "meta": { "next_cursor": "...", "total": 3 }
}`
  },
  {
    method: 'POST',
    path: '/knowledge-bases',
    scope: 'kb:write',
    description: 'Create a new knowledge base',
    requestBody: `{ "name": "Product Docs", "description": "Internal product documentation" }`,
    responseBody: `{ "status": "success", "data": { "id": "uuid", ... } }`
  },
  {
    method: 'POST',
    path: '/knowledge-bases/{id}/documents',
    scope: 'kb:write',
    description: 'Upload a document to a KB (multipart/form-data)',
    responseBody: `{
  "status": "success",
  "data": {
    "id": "uuid",
    "filename": "guide.pdf",
    "status": "pending"
  }
}`
  },
  {
    method: 'GET',
    path: '/knowledge-bases/{id}/documents',
    scope: 'kb:read',
    description: 'List documents in a knowledge base',
    responseBody: `{
  "status": "success",
  "data": [{ "id": "uuid", "filename": "guide.pdf", "status": "ready", "size_bytes": 102400 }]
}`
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
    workflowEndpoints: WORKFLOW_ENDPOINTS,
    kbEndpoints: KB_ENDPOINTS,
    scheduleEndpoints: SCHEDULE_ENDPOINTS,
    secretEndpoints: SECRET_ENDPOINTS,
    approvalEndpoints: APPROVAL_ENDPOINTS,
    streamingEndpoints: STREAMING_ENDPOINTS
  }
}
