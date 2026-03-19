<script setup lang="ts">
import type { CustomToolTestResponse } from '~/types/custom-tool'

const props = defineProps<{ result: CustomToolTestResponse }>()

const formattedHeaders = computed(() =>
  JSON.stringify(props.result.headers, null, 2)
)

const hasHeaders = computed(() =>
  Object.keys(props.result.headers).length > 0
)
</script>

<template>
  <div class="mt-4 space-y-3">
    <div class="flex items-center gap-2">
      <UBadge
        :color="result.is_error ? 'error' : 'success'"
        variant="subtle"
      >
        {{ result.is_error ? 'Error' : `${result.status_code}` }}
      </UBadge>
      <span class="text-xs text-muted">{{ result.latency_ms }}ms</span>
    </div>

    <div
      v-if="result.is_error && result.error_message"
      class="p-3 rounded-lg bg-red-50 dark:bg-red-950 text-sm text-error"
    >
      {{ result.error_message }}
    </div>

    <div
      v-if="hasHeaders"
      class="space-y-1"
    >
      <p class="text-xs font-medium text-muted">
        Response Headers
      </p>
      <pre class="text-xs bg-elevated p-3 rounded-lg overflow-auto max-h-24">{{ formattedHeaders }}</pre>
    </div>

    <div v-if="result.body">
      <p class="text-xs font-medium text-muted mb-1">
        Response Body
      </p>
      <pre class="text-xs bg-elevated p-3 rounded-lg overflow-auto max-h-64">{{ result.body }}</pre>
    </div>
  </div>
</template>
