<script setup lang="ts">
import type { McpServerToolOut } from '~/types/mcp-server'

interface Props {
  tools: McpServerToolOut[]
  serverId: string
  lastError?: string | null
  discoverLoading: boolean
}

const props = defineProps<Props>()

defineEmits<{
  discover: []
}>()

const enabledToolCount = computed(() => props.tools.filter(t => t.is_enabled).length)
</script>

<template>
  <div>
    <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-5">
      <div>
        <h3 class="text-sm font-semibold">
          Discovered Tools
        </h3>
        <p class="text-xs text-muted mt-0.5">
          {{ enabledToolCount }} of {{ tools.length }} tool{{ tools.length !== 1 ? 's' : '' }} enabled
        </p>
      </div>
      <UButton
        icon="i-lucide-radar"
        :loading="discoverLoading"
        size="sm"
        @click="$emit('discover')"
      >
        Discover Tools
      </UButton>
    </div>

    <!-- Last error -->
    <div
      v-if="lastError"
      class="mb-4 flex items-start gap-2.5 p-3 rounded-lg border border-error-200 dark:border-error-800/50 bg-error-50 dark:bg-error-950/50"
    >
      <UIcon
        name="i-lucide-alert-triangle"
        class="w-4 h-4 text-error-500 shrink-0 mt-0.5"
      />
      <div class="min-w-0">
        <p class="text-xs font-medium text-error-700 dark:text-error-300">
          Last discovery error
        </p>
        <p class="text-xs text-error-600 dark:text-error-400 mt-0.5 font-mono break-all">
          {{ lastError }}
        </p>
      </div>
    </div>

    <McpServerToolList
      :tools="tools"
      :server-id="serverId"
    />
  </div>
</template>
