<script setup lang="ts">
import type { CustomToolTestResponse } from '~/types/custom-tool'

/** What a try / test did: nothing sent (and why), or the answer — what was
 * sent and what came back, credentials masked by the server. */
const props = defineProps<{ result: CustomToolTestResponse }>()

const pretty = computed(() => {
  try {
    return JSON.stringify(JSON.parse(props.result.body), null, 2)
  } catch {
    return props.result.body
  }
})
const tone = computed(() => {
  const s = props.result.status_code
  if (!s) return 'error'
  if (s >= 500 || s >= 400) return 'error'
  return s >= 300 ? 'warning' : 'success'
})
</script>

<template>
  <div
    class="space-y-3"
    role="status"
    data-testid="tool-result"
  >
    <UAlert
      v-if="!result.status_code"
      color="error"
      variant="subtle"
      icon="i-lucide-circle-x"
      title="Nothing was sent"
      :description="result.error_message ?? 'It couldn\'t be sent'"
    />
    <template v-else>
      <div class="flex flex-wrap items-center gap-2 text-sm">
        <UBadge
          :color="tone"
          variant="subtle"
          size="md"
        >
          {{ result.status_code }} {{ result.reason }}
        </UBadge>
        <span class="text-toned tabular-nums">{{ result.latency_ms }} ms</span>
        <span
          v-if="result.is_error"
          class="text-error-700 dark:text-error-300"
        >An agent sees this as a failed call.</span>
      </div>
      <p
        v-if="result.request"
        class="text-xs text-toned break-all font-mono"
      >
        {{ result.request.method }} {{ result.request.url }}<template v-if="result.request.headers.length">
          · headers: {{ result.request.headers.join(', ') }}
        </template>
      </p>
      <details class="text-xs">
        <summary class="cursor-pointer text-toned">
          Response headers ({{ Object.keys(result.headers).length }})
        </summary>
        <pre
          class="mt-1 p-2 rounded-md bg-elevated/50 overflow-x-auto max-h-48"
          tabindex="0"
        >{{ Object.entries(result.headers).map(([k, v]) => `${k}: ${v}`).join('\n') }}</pre>
      </details>
      <pre
        class="text-xs p-3 rounded-lg bg-elevated/50 overflow-auto max-h-96 whitespace-pre-wrap wrap-break-word"
        tabindex="0"
        aria-label="Response body"
      >{{ pretty || '(empty body)' }}</pre>
      <p
        v-if="result.truncated"
        class="text-xs text-toned"
      >
        Cut here — an agent sees up to 10 KB of it.
      </p>
    </template>
  </div>
</template>
