<script setup lang="ts">
import type { WebhookOut } from '~/types/webhook'
import { useRegenerateTokenMutation } from '~/queries/useWebhooks'

const props = defineProps<{
  webhook: WebhookOut
  agentId: string
}>()

const toast = useToast()
const config = useRuntimeConfig()

const regenerateMutation = useRegenerateTokenMutation(() => props.agentId)

const fullTriggerUrl = computed(() => {
  const base = (config.public.apiBase as string).replace('/api/v1', '')
  return `${base}${props.webhook.trigger_url}`
})

async function onCopy() {
  await navigator.clipboard.writeText(fullTriggerUrl.value)
  toast.add({ title: 'URL copied to clipboard', color: 'success' })
}

async function onRegenerate() {
  try {
    await regenerateMutation.mutateAsync()
    toast.add({ title: 'Token regenerated', color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to regenerate token.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}
</script>

<template>
  <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-5 space-y-4">
    <div class="flex items-center gap-2">
      <div class="flex items-center justify-center w-8 h-8 rounded-lg bg-primary/10">
        <UIcon
          name="i-lucide-link"
          class="w-4 h-4 text-primary"
        />
      </div>
      <div>
        <h3 class="text-sm font-semibold">
          Trigger URL
        </h3>
        <p class="text-xs text-muted">
          POST to this URL to trigger a run
        </p>
      </div>
    </div>

    <div class="flex gap-2">
      <UInput
        :model-value="fullTriggerUrl"
        readonly
        class="flex-1 font-mono text-xs"
        size="sm"
      />
      <UTooltip text="Copy URL">
        <UButton
          icon="i-lucide-copy"
          size="sm"
          color="neutral"
          variant="outline"
          @click="onCopy"
        />
      </UTooltip>
    </div>

    <div class="flex items-center justify-between">
      <div class="flex items-center gap-3 text-xs text-muted">
        <span v-if="webhook.total_triggers > 0">
          {{ webhook.total_triggers }} trigger{{ webhook.total_triggers !== 1 ? 's' : '' }}
        </span>
        <span v-if="webhook.last_triggered_at">
          Last: {{ formatTimeAgo(webhook.last_triggered_at) }}
        </span>
      </div>
      <UButton
        icon="i-lucide-refresh-cw"
        size="xs"
        color="neutral"
        variant="ghost"
        :loading="regenerateMutation.isPending.value"
        @click="onRegenerate"
      >
        Regenerate
      </UButton>
    </div>

    <div class="rounded-lg bg-gray-50 dark:bg-gray-800/50 p-3">
      <p class="text-xs text-muted mb-1 font-medium">
        Example request
      </p>
      <code class="text-xs text-muted break-all">
        curl -X POST {{ fullTriggerUrl }} -H "Content-Type: application/json" -d '{"task": "..."}'
      </code>
    </div>
  </div>
</template>
