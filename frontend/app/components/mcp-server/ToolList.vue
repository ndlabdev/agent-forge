<script setup lang="ts">
import type { McpServerToolOut } from '~/types/mcp-server'
import { useToggleMcpToolMutation } from '~/queries/useMcpServers'

const props = defineProps<{
  tools: McpServerToolOut[]
  serverId: string
}>()

const toggleTool = useToggleMcpToolMutation(() => props.serverId)
const togglingId = ref<string | null>(null)

async function onToggle(toolId: string, isEnabled: boolean) {
  togglingId.value = toolId
  try {
    await toggleTool.mutateAsync({ toolId, isEnabled })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to toggle tool.')
    useToast().add({ title: 'Error', description: msg, color: 'error' })
  } finally {
    togglingId.value = null
  }
}
</script>

<template>
  <div class="space-y-2">
    <div
      v-if="tools.length === 0"
      class="text-sm text-muted text-center py-8 border border-dashed border-default rounded-lg"
    >
      No tools discovered yet. Click "Discover Tools" to scan the server.
    </div>

    <div
      v-for="tool in tools"
      :key="tool.id"
      class="flex items-start gap-3 p-3 rounded-lg border border-default"
    >
      <USwitch
        :model-value="tool.is_enabled"
        :loading="togglingId === tool.id"
        @update:model-value="onToggle(tool.id, $event)"
      />
      <div class="flex-1 min-w-0">
        <p class="text-sm font-medium font-mono">
          {{ tool.name }}
        </p>
        <p
          v-if="tool.description"
          class="text-xs text-muted mt-0.5 line-clamp-2"
        >
          {{ tool.description }}
        </p>
        <details
          v-if="tool.input_schema && Object.keys(tool.input_schema).length > 0"
          class="mt-1"
        >
          <summary class="text-[11px] text-muted cursor-pointer hover:text-primary">
            Input schema
          </summary>
          <pre class="text-[11px] text-muted font-mono mt-1 p-2 rounded bg-elevated overflow-x-auto max-h-32">{{ JSON.stringify(tool.input_schema, null, 2) }}</pre>
        </details>
      </div>
    </div>
  </div>
</template>
