<script setup lang="ts">
import type { McpTestResponse } from '~/types/mcp-server'

interface Props {
  testResult: McpTestResponse | null
  loading: boolean
}

defineProps<Props>()

defineEmits<{
  test: []
}>()
</script>

<template>
  <div class="space-y-5">
    <div>
      <h3 class="text-sm font-semibold">
        Test Connection
      </h3>
      <p class="text-xs text-muted mt-0.5">
        Verify connectivity to the MCP server and check available tools.
      </p>
    </div>

    <UButton
      icon="i-lucide-zap"
      :loading="loading"
      @click="$emit('test')"
    >
      Test Connection
    </UButton>

    <!-- Test result -->
    <div
      v-if="testResult"
      class="rounded-lg border overflow-hidden"
      :class="testResult.connected
        ? 'border-success-200 dark:border-success-800/50'
        : 'border-error-200 dark:border-error-800/50'"
    >
      <!-- Result header -->
      <div
        class="flex items-center gap-2.5 px-4 py-3"
        :class="testResult.connected
          ? 'bg-success-50 dark:bg-success-950/50'
          : 'bg-error-50 dark:bg-error-950/50'"
      >
        <UIcon
          :name="testResult.connected ? 'i-lucide-check-circle' : 'i-lucide-x-circle'"
          class="w-5 h-5 shrink-0"
          :class="testResult.connected ? 'text-success-500' : 'text-error-500'"
        />
        <span class="text-sm font-medium">
          {{ testResult.connected ? 'Connected successfully' : 'Connection failed' }}
        </span>
      </div>

      <!-- Result body -->
      <div class="px-4 py-3 space-y-3 bg-white dark:bg-gray-900">
        <p
          v-if="testResult.error"
          class="text-xs text-error-600 dark:text-error-400 font-mono break-all"
        >
          {{ testResult.error }}
        </p>

        <template v-if="testResult.connected && testResult.tool_names">
          <p class="text-xs text-muted">
            {{ testResult.tools_count }} tool{{ testResult.tools_count !== 1 ? 's' : '' }} available:
          </p>
          <div class="flex flex-wrap gap-1.5">
            <UBadge
              v-for="name in testResult.tool_names"
              :key="name"
              size="xs"
              color="neutral"
              variant="subtle"
            >
              {{ name }}
            </UBadge>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>
