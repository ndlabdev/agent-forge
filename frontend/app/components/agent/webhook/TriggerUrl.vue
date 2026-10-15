<script setup lang="ts">
import type { WebhookOut } from '~/types/webhook'
import { useRegenerateTokenMutation, useUpdateWebhookMutation } from '~/queries/useWebhooks'

const props = defineProps<{
  webhook: WebhookOut
  agentId: string
}>()

const toast = useToast()
const config = useRuntimeConfig()
const regenerateMutation = useRegenerateTokenMutation(() => props.agentId)
const updateMutation = useUpdateWebhookMutation(() => props.agentId)

// The URL holds a secret that is kept only hashed: it is shown once, right
// after it is made (enable, regenerate), for as long as this page is open.
const shownUrl = useState<string | null>(`webhook-url-${props.agentId}`, () => null)
const base = computed(() => (config.public.apiBase as string).replace('/api/v1', ''))
const fullUrl = computed(() => shownUrl.value ? `${base.value}${shownUrl.value}` : null)
const masked = computed(() => `${base.value}/api/v1/webhooks/••••••••${props.webhook.token_hint ?? ''}/trigger`)

async function onCopy() {
  if (!fullUrl.value) return
  await navigator.clipboard.writeText(fullUrl.value)
  toast.add({ title: 'URL copied to clipboard', color: 'success' })
}

const confirmRegenerate = ref(false)
async function onRegenerate() {
  confirmRegenerate.value = false
  try {
    const res = await regenerateMutation.mutateAsync()
    shownUrl.value = res.data?.trigger_url ?? null
    toast.add({ title: 'New trigger URL', description: 'Copy it now — it won\'t be shown again. The old URL no longer works.', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to regenerate the URL.'), color: 'error' })
  }
}

// The task: what the sender's JSON becomes. Empty: the body's own "task".
const template = ref(props.webhook.task_template ?? '')
watch(() => props.webhook.task_template, (v) => {
  template.value = v ?? ''
})
const templateChanged = computed(() => (template.value.trim() || null) !== (props.webhook.task_template ?? null))
async function onSaveTemplate() {
  try {
    await updateMutation.mutateAsync({ task_template: template.value })
    toast.add({ title: 'Task template saved', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err), color: 'error' })
  }
}

// Answers go back to whoever holds the URL only if the owner says so.
async function onReturnResult(on: boolean) {
  try {
    await updateMutation.mutateAsync({ return_result: on })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err), color: 'error' })
  }
}

const example = computed(() => `curl -X POST ${fullUrl.value ?? masked.value} \\
  -H "Content-Type: application/json" \\
  -H "Idempotency-Key: event-123" \\
  -d '${props.webhook.task_template ? '{"any": "json you send"}' : '{"task": "..."}'}'`)
</script>

<template>
  <div class="rounded-xl border border-default bg-default p-5 space-y-4">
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
          POST JSON to this URL to start a run — from Zapier, Make, n8n, a form, CI…
        </p>
      </div>
    </div>

    <div
      v-if="fullUrl"
      class="space-y-2"
      data-testid="trigger-url-once"
    >
      <div class="flex gap-2">
        <UInput
          :model-value="fullUrl"
          readonly
          class="flex-1 text-xs"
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
      <p class="text-xs text-amber-700 dark:text-amber-300">
        Copy it now — it holds a secret that isn't stored, so it won't be shown again.
      </p>
    </div>
    <div
      v-else
      class="flex items-center gap-2"
    >
      <code
        class="flex-1 truncate rounded-md bg-elevated/50 px-2 py-1.5 text-xs text-muted"
        data-testid="trigger-url-masked"
      >{{ masked }}</code>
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
        data-testid="trigger-regenerate"
        @click="confirmRegenerate = true"
      >
        {{ fullUrl ? 'Regenerate' : 'Get a new URL' }}
      </UButton>
    </div>

    <UFormField
      label="Task"
      help="What the JSON you send becomes. Use {{payload}} for all of it, {{payload.a.b}} or {{payload.items.0.name}} for one value. Empty: send {&quot;task&quot;: &quot;…&quot;}."
    >
      <UTextarea
        v-model="template"
        :rows="3"
        placeholder="e.g. Review the pull request '{{payload.pull_request.title}}' and list the risks."
        class="w-full font-mono text-xs"
        data-testid="trigger-template"
      />
    </UFormField>
    <div
      v-if="templateChanged"
      class="flex justify-end"
    >
      <UButton
        size="xs"
        :loading="updateMutation.isPending.value"
        data-testid="trigger-template-save"
        @click="onSaveTemplate"
      >
        Save task
      </UButton>
    </div>

    <UCheckbox
      id="webhook-return-result"
      :model-value="!!webhook.return_result"
      label="Return answers to the caller"
      description="Whoever has the URL can then read the agent's answers (?wait=30). Off: they only learn that a run started; answers go to your callback."
      data-testid="trigger-return-result"
      @update:model-value="onReturnResult(Boolean($event))"
    />

    <div class="rounded-lg bg-elevated/50 p-3 space-y-1">
      <p class="text-xs text-muted font-medium">
        Example request
      </p>
      <pre class="text-xs text-muted whitespace-pre-wrap break-all">{{ example }}</pre>
      <p class="text-xs text-muted">
        The same <code>Idempotency-Key</code> within 24 hours returns the same run instead of a second one.
        <template v-if="webhook.return_result">
          Add <code>?wait=30</code> to get the answer back if the run ends within 30 seconds.
        </template>
      </p>
    </div>

    <CommonConfirmModal
      :open="confirmRegenerate"
      title="Get a new trigger URL?"
      description="The current URL stops working at once — anything that calls it must be given the new one."
      confirm-label="Get a new URL"
      confirm-color="primary"
      @close="confirmRegenerate = false"
      @confirm="onRegenerate"
    />
  </div>
</template>
