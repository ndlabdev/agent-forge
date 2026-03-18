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

  return { baseUrl, curlExample, pythonExample, jsExample, errorResponsesExample }
}
