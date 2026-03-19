import type { EndpointDef } from '~/types/ui'

export function useDeveloperExamples() {
  const baseUrl = computed(() => `${useRequestURL().origin}/api/v1`)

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

  const errorResponsesExample = `// 401 — Missing or invalid key
{ "detail": { "code": "INVALID_API_KEY", "message": "..." } }

// 403 — Insufficient scope
{ "detail": { "code": "INSUFFICIENT_SCOPE", "message": "..." } }

// 429 — Rate limited
{ "detail": { "code": "RATE_LIMITED", "message": "..." } }`

  const agentEndpoints: EndpointDef[] = [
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

  const runEndpoints: EndpointDef[] = [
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

  const METHOD_COLORS: Record<string, string> = {
    GET: 'text-emerald-600 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-950/40',
    POST: 'text-blue-600 dark:text-blue-400 bg-blue-50 dark:bg-blue-950/40',
    PUT: 'text-amber-600 dark:text-amber-400 bg-amber-50 dark:bg-amber-950/40',
    DELETE: 'text-red-600 dark:text-red-400 bg-red-50 dark:bg-red-950/40'
  }

  return {
    baseUrl,
    curlExample,
    pythonExample,
    jsExample,
    errorResponsesExample,
    agentEndpoints,
    runEndpoints,
    METHOD_COLORS
  }
}
