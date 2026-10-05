<script setup lang="ts">
import { useInteropQuery, useUpdateInteropMutation } from '~/queries/useInterop'
import { useUserQuery } from '~/queries/useUser'
import { getErrorMessage } from '~/utils/error'

const props = defineProps<{ agentId: string, agentName: string, agentDescription?: string | null }>()
const toast = useToast()

const { data: userData } = useUserQuery()
const tierBlocked = computed(() => (userData.value?.data?.tier ?? 'free') === 'free')

const { data, isLoading } = useInteropQuery(() => props.agentId)
const settings = computed(() => data.value?.data ?? null)
const update = useUpdateInteropMutation(() => props.agentId)

const form = reactive({ mcp: false, a2a: false, tool_name: '', tool_description: '' })
watch(settings, (s) => {
  if (!s) return
  form.mcp = s.mcp
  form.a2a = s.a2a
  form.tool_name = s.tool_name ?? ''
  form.tool_description = s.tool_description ?? ''
}, { immediate: true })
const dirty = computed(() => {
  const s = settings.value
  return !!s && (form.mcp !== s.mcp || form.a2a !== s.a2a || form.tool_name !== (s.tool_name ?? '')
    || form.tool_description !== (s.tool_description ?? ''))
})

async function save() {
  try {
    await update.mutateAsync({
      mcp: form.mcp,
      a2a: form.a2a,
      tool_name: form.tool_name.trim() || null,
      tool_description: form.tool_description.trim() || null
    })
    toast.add({ title: 'Saved', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Could not save', description: getErrorMessage(err), color: 'error' })
  }
}

// ── connection snippets ──
const scope = ref<'agent' | 'all'>('agent')
const mcpUrl = computed(() => settings.value ? (scope.value === 'agent' ? settings.value.urls.mcp_agent : settings.value.urls.mcp_gateway) : '')
const serverName = computed(() => scope.value === 'agent' ? `agentforge-${settings.value?.effective_tool_name ?? 'agent'}`.replace(/_/g, '-') : 'agentforge')
const client = ref<'claude' | 'cursor' | 'vscode' | 'curl'>('claude')
const clients = [
  { label: 'Claude Code', value: 'claude' },
  { label: 'Cursor', value: 'cursor' },
  { label: 'VS Code', value: 'vscode' },
  { label: 'curl', value: 'curl' }
]
const snippet = computed(() => {
  const url = mcpUrl.value
  const name = serverName.value
  switch (client.value) {
    case 'claude':
      return { lang: 'bash' as const, code: `claude mcp add --transport http ${name} ${url} \\\n  --header "Authorization: Bearer $AGENTFORGE_API_KEY"` }
    case 'cursor':
      return { lang: 'json' as const, code: JSON.stringify({ mcpServers: { [name]: { url, headers: { Authorization: 'Bearer ${env:AGENTFORGE_API_KEY}' } } } }, null, 2) }
    case 'vscode':
      return { lang: 'json' as const, code: JSON.stringify({ servers: { [name]: { type: 'http', url, headers: { Authorization: 'Bearer ${env:AGENTFORGE_API_KEY}' } } } }, null, 2) }
    default:
      return {
        lang: 'bash' as const,
        code: `curl -s ${url} \\\n  -H "Authorization: Bearer $AGENTFORGE_API_KEY" \\\n  -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" \\\n  -H "MCP-Protocol-Version: 2025-11-25" \\\n  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'`
      }
  }
})
const a2aSnippet = computed(() => settings.value
  ? `# Agent card\ncurl -s ${settings.value.urls.a2a_card}\n\n# Send a task (A2A 1.0)\ncurl -s ${settings.value.urls.a2a} \\\n  -H "Authorization: Bearer $AGENTFORGE_API_KEY" -H "A2A-Version: 1.0" \\\n  -H "Content-Type: application/json" \\\n  -d '{"jsonrpc":"2.0","id":1,"method":"SendMessage","params":{"message":{"messageId":"m1","role":"ROLE_USER","parts":[{"text":"Hello"}]}}}'`
  : '')

async function copy(text: string) {
  await navigator.clipboard.writeText(text)
  toast.add({ title: 'Copied', color: 'success' })
}
</script>

<template>
  <div
    v-if="tierBlocked"
    class="flex flex-col items-center justify-center gap-3 rounded-xl border border-default bg-muted/20 p-8 text-center"
  >
    <UIcon
      name="i-lucide-lock"
      class="size-8 text-muted"
    />
    <div>
      <p class="text-sm font-semibold">
        Upgrade to Pro
      </p>
      <p class="text-xs text-muted mt-1">
        Call this agent from Claude Code, Cursor, VS Code and other agents over MCP and A2A.
      </p>
    </div>
    <UButton
      to="/settings/billing"
      size="sm"
    >
      View Plans
    </UButton>
  </div>

  <div
    v-else-if="isLoading || !settings"
    class="h-40 rounded-xl bg-muted/30 animate-pulse"
  />

  <div
    v-else
    class="space-y-5"
  >
    <p class="text-xs text-muted max-w-3xl">
      Let other AI tools call this agent: MCP clients (Claude Code, Cursor, VS Code…) see it as a tool, and other
      agents can send it tasks over A2A. Calls run exactly like runs started here — same credits, plan limits,
      knowledge bases and cited sources — and are paid by the owner of the API key.
    </p>

    <UAlert
      v-if="settings.blocked_reason"
      color="warning"
      variant="subtle"
      icon="i-lucide-circle-alert"
      :title="settings.blocked_reason"
    />

    <!-- Settings -->
    <div class="rounded-xl border border-default p-4 space-y-4">
      <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
        <label class="flex items-start gap-3 rounded-lg border border-default p-3 cursor-pointer">
          <USwitch
            v-model="form.mcp"
            :disabled="!!settings.blocked_reason"
          />
          <div>
            <p class="text-sm font-medium">MCP</p>
            <p class="text-xs text-muted">Claude Code, Cursor, VS Code and other MCP clients · {{ settings.calls.mcp }} calls</p>
          </div>
        </label>
        <label class="flex items-start gap-3 rounded-lg border border-default p-3 cursor-pointer">
          <USwitch
            v-model="form.a2a"
            :disabled="!!settings.blocked_reason"
          />
          <div>
            <p class="text-sm font-medium">A2A</p>
            <p class="text-xs text-muted">Agents built with ADK, LangGraph, CrewAI… · {{ settings.calls.a2a }} calls</p>
          </div>
        </label>
      </div>

      <UFormField
        label="Tool name"
        :description="`How MCP clients name this agent. Letters, digits, '_', '-', '.'`"
      >
        <UInput
          v-model="form.tool_name"
          :placeholder="settings.effective_tool_name"
          class="w-full md:w-80"
        />
      </UFormField>
      <UFormField
        label="What should callers use it for?"
        description="Callers' models read this to decide when to call the agent — be specific about what it knows and does well. Leave empty to use the agent's description."
      >
        <UTextarea
          v-model="form.tool_description"
          placeholder="e.g. Answers questions about our cloud storage plans, pricing and billing, using the product documentation."
          :rows="3"
          autoresize
          class="w-full"
        />
        <p
          v-if="!form.tool_description.trim()"
          class="mt-1.5 text-xs text-muted"
        >
          Currently used: <span class="text-default">{{ agentDescription || `Ask the ${agentName} agent.` }}</span>
        </p>
      </UFormField>

      <UAlert
        v-if="(form.mcp || form.a2a) && settings.side_effect_tools.length"
        color="neutral"
        variant="subtle"
        icon="i-lucide-info"
        :description="`Outside callers can make this agent use: ${settings.side_effect_tools.join(', ')}. Limit API keys to the agents they need.`"
      />

      <div class="flex justify-end">
        <UButton
          :disabled="!dirty"
          :loading="update.isPending.value"
          @click="save"
        >
          Save
        </UButton>
      </div>
    </div>

    <!-- API key hint -->
    <div
      v-if="settings.mcp || settings.a2a"
      class="rounded-lg bg-muted/30 p-3 text-xs text-muted"
    >
      Callers authenticate with a platform API key with the scopes <code>agents:read</code>, <code>runs:create</code>
      and <code>runs:read</code> — create one in
      <NuxtLink
        to="/settings/developer"
        class="text-primary underline-offset-2 hover:underline"
      >Settings → Developer</NuxtLink>
      (you can limit it to this agent), then put it in <code>AGENTFORGE_API_KEY</code>.
    </div>

    <!-- MCP snippets -->
    <div
      v-if="settings.mcp"
      class="space-y-2"
    >
      <div class="flex flex-wrap items-center justify-between gap-2">
        <p class="text-sm font-medium">
          Connect an MCP client
        </p>
        <div class="flex flex-wrap gap-2">
          <USelect
            v-model="scope"
            :items="[{ label: 'This agent only', value: 'agent' }, { label: 'All my MCP agents', value: 'all' }]"
            size="xs"
            class="w-44"
          />
          <UTabs
            v-model="client"
            :items="clients"
            :content="false"
            size="xs"
          />
        </div>
      </div>
      <div class="relative">
        <DeveloperCodeBlock
          :code="snippet.code"
          :lang="snippet.lang"
        />
        <UButton
          icon="i-lucide-copy"
          size="xs"
          color="neutral"
          variant="soft"
          class="absolute top-2 right-2"
          aria-label="Copy"
          @click="copy(snippet.code)"
        />
      </div>
      <p class="text-xs text-muted">
        Endpoint: <code>{{ mcpUrl }}</code> · Streamable HTTP, MCP 2025-03-26 → 2026-07-28. Long tasks (Deep Research)
        return a <code>run_id</code> after ~45 s; the client's model then calls <code>get_run_result</code>.
      </p>
    </div>

    <!-- A2A -->
    <div
      v-if="settings.a2a"
      class="space-y-2"
    >
      <p class="text-sm font-medium">
        Connect an A2A agent
      </p>
      <div class="relative">
        <DeveloperCodeBlock
          :code="a2aSnippet"
          lang="bash"
        />
        <UButton
          icon="i-lucide-copy"
          size="xs"
          color="neutral"
          variant="soft"
          class="absolute top-2 right-2"
          aria-label="Copy"
          @click="copy(a2aSnippet)"
        />
      </div>
      <p class="text-xs text-muted">
        Agent card: <code>{{ settings.urls.a2a_card }}</code> · A2A 1.0 and 0.3 (JSON-RPC), streaming supported.
      </p>
    </div>
  </div>
</template>
