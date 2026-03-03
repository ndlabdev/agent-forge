<script setup lang="ts">
import type { WebhookOut } from '~/types/webhook'
import type { FormSubmitEvent } from '#ui/types'
import { webhookCallbackSchema, type WebhookCallbackForm } from '~/validations/webhook'
import { useUpdateWebhookMutation, useTestWebhookMutation } from '~/queries/useWebhooks'

const EVENTS = [
  { key: 'success', label: 'Run completed successfully', icon: 'i-lucide-circle-check' },
  { key: 'error', label: 'Run failed with error', icon: 'i-lucide-circle-x' },
  { key: 'timeout', label: 'Run timed out', icon: 'i-lucide-clock' },
] as const

const props = defineProps<{
  webhook: WebhookOut
  agentId: string
}>()

const toast = useToast()

const updateMutation = useUpdateWebhookMutation(() => props.agentId)
const testMutation = useTestWebhookMutation(() => props.agentId)

const form = reactive<WebhookCallbackForm>({
  callback_url: '',
  callback_secret: '',
  events: [],
  is_active: true
})

watch(() => props.webhook, (w) => {
  form.callback_url = w.callback_url ?? ''
  form.callback_secret = ''
  form.events = [...w.events]
  form.is_active = w.is_active
}, { immediate: true })

function toggleEvent(event: string, value: boolean | string) {
  const checked = Boolean(value)
  if (checked && !form.events.includes(event)) {
    form.events = [...form.events, event]
  } else if (!checked) {
    form.events = form.events.filter(e => e !== event)
  }
}

async function onSubmit(event: FormSubmitEvent<WebhookCallbackForm>) {
  try {
    const body: Record<string, unknown> = {
      callback_url: event.data.callback_url,
      events: event.data.events,
      is_active: event.data.is_active
    }
    if (event.data.callback_secret) {
      body.callback_secret = event.data.callback_secret
    }
    await updateMutation.mutateAsync(body as any)
    form.callback_secret = ''
    toast.add({ title: 'Webhook settings saved', color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to save webhook settings.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

async function onTest() {
  try {
    const res = await testMutation.mutateAsync()
    if (res.data.delivered) {
      toast.add({ title: `Test delivered (${res.data.status_code})`, color: 'success' })
    } else {
      toast.add({
        title: 'Test failed',
        description: res.data.error ?? `Status ${res.data.status_code}`,
        color: 'error',
      })
    }
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to send test.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}
</script>

<template>
  <UForm
    :schema="webhookCallbackSchema"
    :state="form"
    class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-5 space-y-5"
    @submit="onSubmit"
  >
    <div class="flex items-center justify-between">
      <div class="flex items-center gap-2">
        <div class="flex items-center justify-center w-8 h-8 rounded-lg bg-primary/10">
          <UIcon
            name="i-lucide-arrow-up-right"
            class="w-4 h-4 text-primary"
          />
        </div>
        <div>
          <h3 class="text-sm font-semibold">
            Callback Settings
          </h3>
          <p class="text-xs text-muted">
            Receive notifications when runs complete
          </p>
        </div>
      </div>
      <USwitch
        v-model="form.is_active"
        size="sm"
      />
    </div>

    <!-- Callback URL -->
    <UFormField
      label="Callback URL"
      name="callback_url"
      description="We'll send a POST request to this URL when a run completes."
      required
    >
      <UInput
        v-model="form.callback_url"
        placeholder="https://your-server.com/webhook"
        class="w-full"
      />
    </UFormField>

    <!-- Callback Secret -->
    <UFormField
      label="Signing Secret"
      name="callback_secret"
    >
      <template #description>
        Sign payloads with HMAC-SHA256. Verify via <code class="text-xs font-mono">X-Webhook-Signature</code> header.
        <span
          v-if="webhook.callback_secret_hint"
          class="ml-1"
        >Current: <code class="text-xs font-mono">{{ webhook.callback_secret_hint }}</code></span>
      </template>
      <UInput
        v-model="form.callback_secret"
        placeholder="Leave empty to keep current"
        type="password"
        class="w-full"
      />
    </UFormField>

    <!-- Events -->
    <UFormField
      label="Events"
      name="events"
      required
    >
      <div class="flex flex-col gap-2">
        <UCheckbox
          v-for="event in EVENTS"
          :key="event.key"
          :model-value="form.events.includes(event.key)"
          :label="event.label"
          @update:model-value="toggleEvent(event.key, $event)"
        />
      </div>
    </UFormField>

    <!-- Last callback info -->
    <p
      v-if="webhook.last_callback_at"
      class="text-xs text-muted"
    >
      Last callback: {{ formatTimeAgo(webhook.last_callback_at) }}
    </p>

    <!-- Actions -->
    <div class="flex items-center gap-2 pt-1">
      <UButton
        icon="i-lucide-save"
        size="sm"
        type="submit"
        :loading="updateMutation.isPending.value"
      >
        Save Settings
      </UButton>
      <UButton
        v-if="form.callback_url"
        icon="i-lucide-send"
        size="sm"
        color="neutral"
        variant="outline"
        :loading="testMutation.isPending.value"
        @click="onTest"
      >
        Send Test
      </UButton>
    </div>
  </UForm>
</template>
