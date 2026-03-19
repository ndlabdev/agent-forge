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
    <UEmpty
      v-if="tools.length === 0"
      icon="i-lucide-wrench"
      title="No tools discovered"
      description="Click &quot;Discover Tools&quot; to scan the server for available tools."
    />

    <div
      v-for="tool in tools"
      :key="tool.id"
      class="flex items-start gap-3 p-3 rounded-lg border border-gray-200 dark:border-gray-800 transition-opacity"
      :class="{ 'opacity-50': !tool.is_enabled }"
    >
      <USwitch
        :model-value="tool.is_enabled"
        :loading="togglingId === tool.id"
        class="mt-0.5"
        @update:model-value="onToggle(tool.id, $event)"
      />
      <div class="flex-1 min-w-0">
        <p class="text-sm font-medium font-mono truncate">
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
          class="mt-2"
        >
          <summary class="text-[11px] text-muted cursor-pointer hover:text-primary transition-colors select-none">
            View input schema
          </summary>
          <pre class="text-[11px] text-muted font-mono mt-1 p-2 rounded-md bg-gray-50 dark:bg-gray-900 overflow-x-auto max-h-32 border border-gray-100 dark:border-gray-800">{{ JSON.stringify(tool.input_schema, null, 2) }}</pre>
        </details>
      </div>
    </div>
  </div>
</template>
