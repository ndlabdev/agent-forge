<script setup lang="ts">
import type { McpServerToolOut } from '~/types/mcp-server'
import { useToggleMcpToolMutation } from '~/queries/useMcpServers'

const props = defineProps<{
  tools: McpServerToolOut[]
  serverId: string
}>()

const toggleTool = useToggleMcpToolMutation(() => props.serverId)
const busy = ref<string | null>(null)

// docs/MCP_SERVERS_PLAN.md §7.3: a tool reaches agents only approved and on.
const RISK: Record<string, { label: string, color: 'success' | 'warning' | 'error' }> = {
  read_only: { label: 'Read-only', color: 'success' },
  writes: { label: 'Can change data', color: 'warning' },
  destructive: { label: 'Can delete', color: 'error' }
}
const FLAG: Record<string, string> = {
  instructions: 'Its description gives the model orders',
  hidden_text: 'Its description hides text',
  names_other_tools: 'It tells the model to use other tools',
  sends_data: 'It talks about sending data somewhere',
  links: 'Its description has links',
  long: 'Its description is very long'
}

async function update(tool: McpServerToolOut, body: { isEnabled?: boolean, askBefore?: boolean }) {
  busy.value = tool.id
  try {
    await toggleTool.mutateAsync({ toolId: tool.id, ...body })
  } catch (err: unknown) {
    useToast().add({ title: 'Couldn\'t change it', description: getErrorMessage(err, ''), color: 'error' })
  } finally {
    busy.value = null
  }
}
</script>

<template>
  <div class="primary-aa space-y-2">
    <UEmpty
      v-if="tools.length === 0"
      icon="i-lucide-wrench"
      title="No tools discovered"
      description="Click &quot;Discover Tools&quot; to scan the server for available tools."
    />

    <div
      v-for="tool in tools"
      :key="tool.id"
      class="flex items-start gap-3 p-3 rounded-lg border"
      :class="tool.state === 'changed' ? 'border-warning/60 bg-warning/5' : 'border-default'"
    >
      <USwitch
        :model-value="tool.is_enabled && tool.state === 'approved'"
        :loading="busy === tool.id"
        :disabled="tool.state === 'gone'"
        :aria-label="tool.state === 'approved' && tool.is_enabled ? `Turn off ${tool.name}` : `Turn on ${tool.name}`"
        class="mt-0.5"
        @update:model-value="(v: boolean) => update(tool, { isEnabled: v })"
      />
      <div class="flex-1 min-w-0 space-y-1">
        <div class="flex flex-wrap items-center gap-1.5">
          <span class="text-sm font-medium">{{ tool.title || tool.name }}</span>
          <UBadge
            v-if="tool.risk"
            :color="RISK[tool.risk]?.color"
            variant="outline"
            size="md"
          >
            {{ RISK[tool.risk]?.label }}
          </UBadge>
          <UBadge
            v-if="tool.state === 'new'"
            color="neutral"
            variant="outline"
            size="md"
          >
            New — off
          </UBadge>
          <UBadge
            v-else-if="tool.state === 'changed'"
            color="warning"
            variant="outline"
            size="md"
          >
            Changed — held back until you turn it on again
          </UBadge>
          <UBadge
            v-else-if="tool.state === 'gone'"
            color="neutral"
            variant="outline"
            size="md"
          >
            No longer on the server
          </UBadge>
        </div>
        <p
          v-if="tool.description"
          class="text-xs text-toned whitespace-pre-wrap wrap-break-word"
        >
          {{ tool.description }}
        </p>
        <ul
          v-if="tool.flags?.length"
          class="space-y-0.5"
        >
          <li
            v-for="f in tool.flags"
            :key="f.code"
            class="text-xs text-warning flex items-start gap-1"
          >
            <UIcon
              name="i-lucide-triangle-alert"
              class="size-3.5 mt-0.5 shrink-0"
            />
            <span>{{ FLAG[f.code] ?? f.code }}<template v-if="f.detail"> ({{ f.detail }})</template></span>
          </li>
        </ul>
        <USwitch
          v-if="tool.state !== 'gone'"
          :model-value="tool.ask_before !== false"
          size="sm"
          :label="tool.ask_before !== false ? 'Agents ask before running it' : 'Agents run it without asking (marked read-only)'"
          :disabled="busy === tool.id"
          @update:model-value="(v: boolean) => update(tool, { askBefore: v })"
        />
        <details
          v-if="tool.input_schema && Object.keys(tool.input_schema).length > 0"
        >
          <summary class="text-xs text-toned cursor-pointer select-none">
            Parameters
          </summary>
          <pre class="text-xs text-toned mt-1 p-2 rounded-md bg-elevated/50 overflow-x-auto max-h-48">{{ JSON.stringify(tool.input_schema, null, 2) }}</pre>
        </details>
      </div>
    </div>
  </div>
</template>
