<script setup lang="ts">
import type { ApiResponse } from '~/types/api'
import type { ApiGroup, GuideId } from '~/utils/openapi'
import { KEY_VAR } from '~/utils/openapi'
import { SCOPE_LABELS } from '~/utils/constants'

/** The "Get started" guides (docs/DEVELOPERS_PLAN.md, B's guides on top of
 * the reference): each one a task, its code using your own agent. */
const props = defineProps<{ id: GuideId, base: string, groups: ApiGroup[] }>()
const emit = defineEmits<{ open: [slug: string] }>()

const agentId = ref('')
const AGENT = computed(() => agentId.value || 'AGENT_ID')
const { api } = useApi()
const suites = useQuery({
  queryKey: computed(() => ['evals', 'suites', agentId.value]),
  queryFn: () => api<ApiResponse<{ id: string, name: string }[]>>(`/agents/${agentId.value}/eval-suites`),
  enabled: computed(() => props.id === 'ci' && !!agentId.value)
})
const suiteId = ref('')
watch(() => suites.data.value, (d) => {
  suiteId.value = d?.data?.[0]?.id ?? ''
})
const SUITE = computed(() => suiteId.value || 'SUITE_ID')

const quickstart = computed(() => `curl -X POST "${props.base}/agents/${AGENT.value}/run?wait=60" \\
  -H "X-API-Key: $${KEY_VAR}" \\
  -H "Content-Type: application/json" \\
  -d '{"task": "Draft a reply to: my order arrived damaged"}'`)
const poll = computed(() => `# 202: it is still working — ask for it until "status" is no longer pending / running
curl "${props.base}/runs/RUN_ID" -H "X-API-Key: $${KEY_VAR}"

# Stop it (it ends after the step it is on)
curl -X POST "${props.base}/runs/RUN_ID/cancel" -H "X-API-Key: $${KEY_VAR}"`)
const ci = computed(() => `- name: Test the agent
  env:
    KEY: \${{ secrets.${KEY_VAR} }}
    API: ${props.base}/agents/${AGENT.value}
  run: |
    RUN=$(curl -sf -X POST -H "X-API-Key: $KEY" $API/eval-suites/${SUITE.value}/run | jq -r .data.id)
    until S=$(curl -sf -H "X-API-Key: $KEY" $API/eval-runs/$RUN) &&
          echo "$S" | jq -e '.data.status | test("completed|partial|failed|cancelled")' > /dev/null; do
      sleep 10
    done
    echo "$S" | jq -e '.data.failed == 0'`)
const trigger = computed(() => `curl -X POST "${props.base}/webhooks/YOUR_TRIGGER_TOKEN/trigger?wait=30" \\
  -H "Content-Type: application/json" \\
  -H "Idempotency-Key: order-1042" \\
  -d '{"task": "Draft a reply to: my order arrived damaged"}'`)
const verify = `import hashlib, hmac, time

def verify(raw_body: bytes, header: str, secret: str) -> bool:
    # header: X-AgentForge-Signature, "t=<unix>,v1=<hex>"
    parts = dict(p.split("=", 1) for p in header.split(","))
    if abs(time.time() - int(parts["t"])) > 300:
        return False
    expected = hmac.new(secret.encode(), f"{parts['t']}.".encode() + raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, parts["v1"])`
const mcp = computed(() => `claude mcp add --transport http heedpilot ${props.base}/mcp \\
  --header "Authorization: Bearer $${KEY_VAR}"`)
const a2a = computed(() => `curl ${props.base}/a2a/agents/${AGENT.value}/.well-known/agent-card.json`)

// Keys: what each scope opens, counted from the API's own spec.
const scopes = computed(() => {
  const n = new Map<string, number>()
  for (const g of props.groups) for (const op of g.ops) for (const s of op.scopes) n.set(s, (n.get(s) ?? 0) + 1)
  return [...n].sort(([a], [b]) => a.localeCompare(b))
    .map(([scope, count]) => ({ scope, count, label: SCOPE_LABELS[scope as keyof typeof SCOPE_LABELS] ?? '' }))
})
const slug = (method: string, path: string) => props.groups.flatMap(g => g.ops).find(o => o.method === method && o.path === path)?.slug
function go(method: string, path: string) {
  const s = slug(method, path)
  if (s) emit('open', s)
}
</script>

<template>
  <article
    class="max-w-3xl space-y-6 text-[15px] leading-relaxed"
    data-testid="developer-guide"
  >
    <!-- Quickstart -->
    <template v-if="id === 'quickstart'">
      <header class="space-y-1">
        <h1 class="text-2xl font-semibold">
          Run an agent from your code
        </h1>
        <p class="text-toned">
          One call: the task in, the answer out. About five minutes.
        </p>
      </header>
      <ol class="space-y-6 list-decimal ps-5">
        <li class="space-y-2">
          <p>
            <b>Make an API key</b> with <code>runs:create</code> and <code>runs:read</code>, limited to the agents it needs, in
            <NuxtLink
              to="/settings/developer"
              class="underline underline-offset-4"
            >Settings › API keys</NuxtLink>. Keep it as the environment variable <code>{{ KEY_VAR }}</code>.
          </p>
        </li>
        <li class="space-y-2">
          <p><b>Start a run and wait for its answer</b> (up to 60 seconds):</p>
          <AgentSelectMenu
            v-model="agentId"
            placeholder="Fill in one of your agents"
            aria-label="Agent for the examples"
            class="w-72"
          />
          <DeveloperCodeBlock
            :code="quickstart"
            lang="bash"
          />
          <p class="text-sm text-toned">
            200 with <code>status</code> and <code>result</code> when it ended in time. Credits are taken as for any run.
          </p>
        </li>
        <li class="space-y-2">
          <p><b>When it takes longer</b> — research, a browser, many steps — you get 202 and the run's <code>id</code>:</p>
          <DeveloperCodeBlock
            :code="poll"
            lang="bash"
          />
          <p class="text-sm text-toned">
            A run ends as <code>success</code>, <code>error</code>, <code>timeout</code> or <code>cancelled</code>; it may stop at
            <code>waiting_approval</code> until someone approves a tool. See
            <button
              type="button"
              class="underline underline-offset-4"
              @click="go('POST', '/agents/{agent_id}/run')"
            >
              Start a run
            </button>
            and
            <button
              type="button"
              class="underline underline-offset-4"
              @click="go('POST', '/runs/{run_id}/cancel')"
            >
              Stop a run
            </button>.
          </p>
        </li>
      </ol>
    </template>

    <!-- Keys, scopes and errors -->
    <template v-else-if="id === 'keys'">
      <header class="space-y-1">
        <h1 class="text-2xl font-semibold">
          Keys, scopes and errors
        </h1>
        <p class="text-toned">
          Send the key in <code>X-API-Key</code>. A key works in one space — yours or an organization's — and can be limited to some of its agents.
        </p>
      </header>
      <section class="space-y-2">
        <h2 class="text-base font-semibold">
          Scopes
        </h2>
        <div class="overflow-x-auto rounded-lg border border-default">
          <table class="w-full text-sm">
            <thead>
              <tr class="text-left text-xs text-toned">
                <th class="px-3 py-2 font-medium">
                  Scope
                </th>
                <th class="px-3 py-2 font-medium">
                  Lets the key
                </th>
                <th class="px-3 py-2 font-medium text-right">
                  Endpoints
                </th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="s in scopes"
                :key="s.scope"
                class="border-t border-default"
              >
                <td class="px-3 py-2 font-mono">
                  {{ s.scope }}
                </td>
                <td class="px-3 py-2">
                  {{ s.label }}
                </td>
                <td class="px-3 py-2 text-right tabular-nums">
                  {{ s.count }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
      <section class="space-y-2">
        <h2 class="text-base font-semibold">
          Errors
        </h2>
        <ul class="text-sm space-y-1.5 list-disc ps-5">
          <li><b>401</b> — no key, or it is revoked or expired.</li>
          <li><b>402</b> INSUFFICIENT_CREDITS — top up, or add your own AI key.</li>
          <li><b>403</b> INSUFFICIENT_SCOPE — the key lacks the scope the endpoint lists. KEY_LIMITED_TO_AGENTS — the key reaches only some agents.</li>
          <li><b>404</b> — not there, or outside what the key reaches.</li>
          <li><b>409</b> — not now: e.g. stopping a run that has ended.</li>
          <li><b>422</b> — a field isn't valid; <code>detail</code> names it.</li>
          <li><b>429</b> — 300 requests a minute per key on Pro, 600 on Business. Free plans have no API keys.</li>
        </ul>
        <p class="text-sm text-toned">
          Errors are <code>{"detail": {"code": "…", "message": "…"}}</code>.
        </p>
      </section>
      <section class="space-y-2">
        <h2 class="text-base font-semibold">
          Only in the app, never with a key
        </h2>
        <p class="text-sm">
          Secrets and their values, API keys themselves, buying credits and plans, and an organization's members and settings.
        </p>
      </section>
    </template>

    <!-- CI -->
    <template v-else-if="id === 'ci'">
      <header class="space-y-1">
        <h1 class="text-2xl font-semibold">
          Test an agent in CI
        </h1>
        <p class="text-toned">
          After each deploy, run one of its test suites; fail the build when a case fails.
        </p>
      </header>
      <ol class="space-y-5 list-decimal ps-5">
        <li>
          <b>Make a key</b> with <code>evals:run</code> and <code>evals:read</code>, limited to this agent. Save it as the CI secret <code>{{ KEY_VAR }}</code>.
        </li>
        <li class="space-y-2">
          <p><b>Pick the agent and the suite.</b></p>
          <div class="flex flex-wrap gap-2">
            <AgentSelectMenu
              v-model="agentId"
              placeholder="Agent"
              aria-label="Agent to test"
              class="w-64"
            />
            <USelect
              v-if="suites.data.value?.data?.length"
              v-model="suiteId"
              :items="suites.data.value.data.map(s => ({ label: s.name, value: s.id }))"
              value-key="value"
              aria-label="Test suite"
              class="w-72"
            />
            <p
              v-else-if="agentId && suites.isSuccess.value"
              class="text-sm text-toned self-center"
            >
              No suites yet — make one on the agent's Evals tab.
            </p>
          </div>
        </li>
        <li class="space-y-2">
          <p><b>Add the step</b> (GitHub Actions; any CI with curl and jq works):</p>
          <DeveloperCodeBlock
            :code="ci"
            lang="bash"
          />
          <p class="text-sm text-toned">
            Each case costs what a run costs.
            <button
              type="button"
              class="underline underline-offset-4"
              @click="go('GET', '/agents/{agent_id}/eval-suites/{suite_id}/estimate')"
            >
              Estimate
            </button>
            tells you how much first.
          </p>
        </li>
      </ol>
    </template>

    <!-- Webhooks -->
    <template v-else-if="id === 'webhooks'">
      <header class="space-y-1">
        <h1 class="text-2xl font-semibold">
          Webhooks
        </h1>
        <p class="text-toned">
          A URL per agent that starts a run when another app posts to it — no key, the URL is the secret — and a callback to your server when the run ends.
        </p>
      </header>
      <section class="space-y-2">
        <h2 class="text-base font-semibold">
          Start a run
        </h2>
        <p class="text-sm">
          Turn it on in the agent's <b>Webhooks</b> tab; it shows the URL once.
          <code>Idempotency-Key</code> makes a retry return the same run for a day.
          <code>?wait=</code> (up to 30 seconds) returns the answer, if the webhook is set to return answers.
        </p>
        <DeveloperCodeBlock
          :code="trigger"
          lang="bash"
        />
      </section>
      <section class="space-y-2">
        <h2 class="text-base font-semibold">
          Hear when a run ends
        </h2>
        <p class="text-sm">
          Set a callback URL (HTTPS) and the events — <code>success</code>, <code>error</code>, <code>timeout</code>, <code>cancelled</code>.
          Each delivery is signed in <code>X-AgentForge-Signature</code>; retries keep the same <code>X-AgentForge-Delivery</code> id.
        </p>
        <DeveloperCodeBlock
          :code="verify"
          lang="python"
        />
      </section>
    </template>

    <!-- MCP & A2A -->
    <template v-else-if="id === 'mcp'">
      <header class="space-y-1">
        <h1 class="text-2xl font-semibold">
          Use your agents from Claude Code, Cursor and other agents
        </h1>
        <p class="text-toned">
          Each agent you open in its <b>Connect</b> tab becomes an MCP tool, and an A2A agent other systems can hand work to.
        </p>
      </header>
      <section class="space-y-2">
        <h2 class="text-base font-semibold">
          MCP
        </h2>
        <p class="text-sm">
          The key needs <code>runs:create</code>. It goes in <code>Authorization: Bearer</code>. Every agent the key reaches and that is open to MCP is a tool.
        </p>
        <DeveloperCodeBlock
          :code="mcp"
          lang="bash"
        />
      </section>
      <section class="space-y-2">
        <h2 class="text-base font-semibold">
          A2A
        </h2>
        <AgentSelectMenu
          v-model="agentId"
          placeholder="Fill in one of your agents"
          aria-label="Agent for the A2A example"
          class="w-72"
        />
        <DeveloperCodeBlock
          :code="a2a"
          lang="bash"
        />
        <p class="text-sm text-toned">
          The Connect tab has the exact commands for Cursor, VS Code and A2A clients.
        </p>
      </section>
    </template>
  </article>
</template>
