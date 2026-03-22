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
    responseBody: `{ "status": "success", "data": { "id": "uuid", "filename": "guide.pdf", "status": "pending" } }`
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
    workflowEndpoints: WORKFLOW_ENDPOINTS,
    kbEndpoints: KB_ENDPOINTS,
    scheduleEndpoints: SCHEDULE_ENDPOINTS
  }
}
