<script setup lang="ts">
import { VALID_SCOPES } from '~/types/platform-key'

definePageMeta({ middleware: 'auth' })

const activeTab = ref('authentication')

const tabs = [
  { label: 'Authentication', value: 'authentication', icon: 'i-lucide-lock' },
  { label: 'Agents', value: 'agents', icon: 'i-lucide-bot' },
  { label: 'Runs', value: 'runs', icon: 'i-lucide-play-circle' }
]

const baseUrl = computed(() => `${useRequestURL().origin}/api/v1`)

interface EndpointDef {
  method: 'GET' | 'POST' | 'PUT' | 'DELETE'
  path: string
  scope: string
  description: string
  requestBody?: string
  responseBody: string
}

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

const methodColors: Record<string, string> = {
  GET: 'text-emerald-600 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-950/40',
  POST: 'text-blue-600 dark:text-blue-400 bg-blue-50 dark:bg-blue-950/40',
  PUT: 'text-amber-600 dark:text-amber-400 bg-amber-50 dark:bg-amber-950/40',
  DELETE: 'text-red-600 dark:text-red-400 bg-red-50 dark:bg-red-950/40'
}
</script>

<template>
  <UDashboardPanel id="developers">
    <template #header>
      <UDashboardNavbar title="API Documentation">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/settings/developer"
            icon="i-lucide-key-round"
            size="sm"
            variant="outline"
            color="neutral"
          >
            Manage Keys
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-4xl space-y-6">
        <!-- Hero -->
        <div class="rounded-xl border border-default bg-default p-5 sm:p-6">
          <div class="flex items-center gap-4">
            <div class="flex items-center justify-center size-12 rounded-xl bg-primary-50 dark:bg-primary-950/40 shrink-0">
              <UIcon
                name="i-lucide-terminal"
                class="size-6 text-primary"
              />
            </div>
            <div>
              <h2 class="text-lg font-bold">
                AgentForge REST API
              </h2>
              <p class="text-sm text-muted mt-0.5">
                Manage agents and trigger runs programmatically using your Platform API Key
              </p>
            </div>
          </div>
          <div class="mt-4 font-mono text-xs bg-muted/30 rounded-lg px-4 py-2.5">
            Base URL: <span class="text-primary font-semibold">{{ baseUrl }}</span>
          </div>
        </div>

        <!-- Tabs -->
        <UTabs
          v-model="activeTab"
          :items="tabs"
          class="w-full"
        />

        <!-- Authentication Section -->
        <div
          v-if="activeTab === 'authentication'"
          class="space-y-5"
        >
          <div class="rounded-xl border border-default bg-default p-5 space-y-5">
            <div>
              <h3 class="text-sm font-semibold mb-2">
                Authentication
              </h3>
              <p class="text-sm text-muted leading-relaxed">
                All API requests require a Platform API Key passed via the <code class="font-mono text-xs bg-muted/30 px-1.5 py-0.5 rounded">X-API-Key</code> header. Keys are scoped to specific permissions.
              </p>
            </div>

            <div>
              <h4 class="text-xs font-semibold uppercase tracking-wider text-muted mb-2">
                Example Request
              </h4>
              <div class="font-mono text-xs bg-muted/30 rounded-lg p-4 overflow-x-auto">
                <pre class="whitespace-pre"><span class="text-emerald-600 dark:text-emerald-400">curl</span> -H "X-API-Key: af_live_..." \
  {{ baseUrl }}/agents</pre>
              </div>
            </div>

            <div>
              <h4 class="text-xs font-semibold uppercase tracking-wider text-muted mb-2">
                Available Scopes
              </h4>
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <div
                  v-for="scope in VALID_SCOPES"
                  :key="scope"
                  class="flex items-center gap-2.5 rounded-lg border border-default px-3 py-2.5"
                >
                  <UIcon
                    name="i-lucide-shield-check"
                    class="size-4 text-primary shrink-0"
                  />
                  <code class="font-mono text-xs">{{ scope }}</code>
                </div>
              </div>
            </div>

            <div>
              <h4 class="text-xs font-semibold uppercase tracking-wider text-muted mb-2">
                Rate Limits
              </h4>
              <p class="text-sm text-muted">
                API key requests are limited to <span class="font-semibold text-default">60 requests per minute</span> per key. Exceeding this returns <code class="font-mono text-xs bg-muted/30 px-1.5 py-0.5 rounded">429 Too Many Requests</code>.
              </p>
            </div>

            <div>
              <h4 class="text-xs font-semibold uppercase tracking-wider text-muted mb-2">
                Error Responses
              </h4>
              <div class="font-mono text-xs bg-muted/30 rounded-lg p-4 overflow-x-auto">
                <pre class="whitespace-pre">// 401 — Missing or invalid key
{ "detail": { "code": "INVALID_API_KEY", "message": "..." } }

// 403 — Insufficient scope
{ "detail": { "code": "INSUFFICIENT_SCOPE", "message": "..." } }

// 429 — Rate limited
{ "detail": { "code": "RATE_LIMITED", "message": "..." } }</pre>
              </div>
            </div>
          </div>

          <!-- Code Examples -->
          <div class="rounded-xl border border-default bg-default p-5 space-y-4">
            <h3 class="text-sm font-semibold">
              Code Examples
            </h3>

            <div>
              <h4 class="text-xs font-semibold text-muted mb-2">
                Python
              </h4>
              <div class="font-mono text-xs bg-muted/30 rounded-lg p-4 overflow-x-auto">
                <pre class="whitespace-pre">import requests

API_KEY = "af_live_..."
BASE = "{{ baseUrl }}"
headers = {"X-API-Key": API_KEY}

# List agents
agents = requests.get(f"{BASE}/agents", headers=headers).json()

# Trigger a run
run = requests.post(
    f"{BASE}/agents/{'{agent_id}'}/run",
    headers=headers,
    json={"task": "Summarize today's tech news"}
).json()</pre>
              </div>
            </div>

            <div>
              <h4 class="text-xs font-semibold text-muted mb-2">
                JavaScript
              </h4>
              <div class="font-mono text-xs bg-muted/30 rounded-lg p-4 overflow-x-auto">
                <pre class="whitespace-pre">const API_KEY = "af_live_...";
const BASE = "{{ baseUrl }}";
const headers = { "X-API-Key": API_KEY };

// List agents
const agents = await fetch(`${BASE}/agents`, { headers }).then(r => r.json());

// Trigger a run
const run = await fetch(`${BASE}/agents/${'{agentId}'}/run`, {
  method: "POST",
  headers: { ...headers, "Content-Type": "application/json" },
  body: JSON.stringify({ task: "Summarize today's tech news" })
}).then(r => r.json());</pre>
              </div>
            </div>
          </div>
        </div>

        <!-- Agents Section -->
        <div
          v-if="activeTab === 'agents'"
          class="space-y-4"
        >
          <DeveloperEndpointCard
            v-for="ep in agentEndpoints"
            :key="`${ep.method}-${ep.path}`"
            v-bind="ep"
            :method-colors="methodColors"
          />
        </div>

        <!-- Runs Section -->
        <div
          v-if="activeTab === 'runs'"
          class="space-y-4"
        >
          <DeveloperEndpointCard
            v-for="ep in runEndpoints"
            :key="`${ep.method}-${ep.path}`"
            v-bind="ep"
            :method-colors="methodColors"
          />
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
