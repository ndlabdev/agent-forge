<script setup lang="ts">
import type { WebhookOut, WebhookUpdate, WebhookTestResult } from '~/types/webhook'
import type { FormSubmitEvent } from '#ui/types'
import { webhookCallbackSchema, type WebhookCallbackForm } from '~/validations/webhook'
import { useUpdateWebhookMutation, useTestWebhookMutation } from '~/queries/useWebhooks'

const EVENTS = [
  { key: 'success', label: 'Run completed successfully', icon: 'i-lucide-circle-check' },
  { key: 'error', label: 'Run failed with error', icon: 'i-lucide-circle-x' },
  { key: 'timeout', label: 'Run timed out', icon: 'i-lucide-clock' },
  { key: 'cancelled', label: 'Run stopped', icon: 'i-lucide-circle-stop' }
] as const

// Which runs send a callback, by where they came from (backend core/webhooks.SOURCES).
const SOURCES = [
  { key: 'api', label: 'Started here or by API' },
  { key: 'schedule', label: 'Schedules' },
  { key: 'webhook', label: 'This trigger URL' },
  { key: 'batch', label: 'Batch runs' },
  { key: 'widget', label: 'Website widget' },
  { key: 'mcp', label: 'MCP clients' },
  { key: 'a2a', label: 'Other agents (A2A)' },
  { key: 'chat', label: 'Chat messages' }
] as const

const COLLAPSE_TRANSITION = {
  enterActiveClass: 'transition duration-150 ease-out',
  enterFromClass: 'opacity-0 max-h-0',
  enterToClass: 'opacity-100 max-h-96',
  leaveActiveClass: 'transition duration-100 ease-in',
  leaveFromClass: 'opacity-100 max-h-96',
  leaveToClass: 'opacity-0 max-h-0'
} as const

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
  sources: []
})

// The form follows the saved settings — only when they change (a save, here or
// elsewhere), not on every refetch: a refetch would wipe what is being edited.
watch(() => JSON.stringify([props.webhook.callback_url, props.webhook.events, props.webhook.sources]), () => {
  const w = props.webhook
  form.callback_url = w.callback_url ?? ''
  form.callback_secret = ''
  form.events = [...w.events]
  form.sources = [...(w.sources ?? [])]
}, { immediate: true })

function toggle(list: 'events' | 'sources', key: string, value: boolean | string) {
  const checked = Boolean(value)
  if (checked && !form[list].includes(key)) form[list] = [...form[list], key]
  else if (!checked) form[list] = form[list].filter(e => e !== key)
}

// How a receiver checks a request came from here (X-AgentForge-Signature).
const showVerify = ref(false)
const VERIFY_PYTHON = `import hashlib, hmac, time

def verify(secret: str, header: str, body: bytes, tolerance: int = 300) -> bool:
    parts = dict(p.split("=", 1) for p in header.split(","))
    signed = f"{parts['t']}.".encode() + body          # the raw request body
    expected = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    fresh = abs(time.time() - int(parts["t"])) <= tolerance
    return fresh and hmac.compare_digest(expected, parts["v1"])`
const VERIFY_NODE = `import crypto from 'node:crypto'

export function verify(secret, header, rawBody, tolerance = 300) {
  const parts = Object.fromEntries(header.split(',').map(p => p.split('=')))
  const expected = crypto.createHmac('sha256', secret)
    .update(\`\${parts.t}.\`).update(rawBody).digest('hex')
  const a = Buffer.from(expected), b = Buffer.from(parts.v1 ?? '')
  const fresh = Math.abs(Date.now() / 1000 - Number(parts.t)) <= tolerance
  return fresh && a.length === b.length && crypto.timingSafeEqual(a, b)
}`

async function onSubmit(event: FormSubmitEvent<WebhookCallbackForm>) {
  try {
    const body: WebhookUpdate = {
      callback_url: event.data.callback_url,
      events: event.data.events,
      sources: event.data.sources,
      ...(event.data.callback_secret ? { callback_secret: event.data.callback_secret } : {})
    }
    await updateMutation.mutateAsync(body)
    form.callback_secret = ''
    toast.add({ title: 'Webhook settings saved', color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to save webhook settings.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

const testResult = ref<WebhookTestResult | null>(null)
const showPayload = ref(false)
const showResponse = ref(false)

const isDelivered = computed(() => testResult.value?.delivered ?? false)

const formattedPayload = computed(() =>
  testResult.value?.request_payload
    ? JSON.stringify(testResult.value.request_payload, null, 2)
    : ''
)

async function onTest() {
  testResult.value = null
  showPayload.value = false
  showResponse.value = false
  try {
    const res = await testMutation.mutateAsync(form.callback_url)
    testResult.value = res.data
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to send test.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

function dismissResult() {
  testResult.value = null
  showPayload.value = false
  showResponse.value = false
}
</script>

<template>
  <div class="space-y-4">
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
      </div>

      <div
        v-if="webhook.callback_paused_reason"
        class="rounded-md bg-warning/10 px-3 py-2 text-xs text-amber-700 dark:text-amber-300"
        data-testid="callback-paused"
      >
        {{ webhook.callback_paused_reason }}. Fix the endpoint, then save to turn the callback back on.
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
          Signs each request: <code class="text-xs">X-AgentForge-Signature: t=…,v1=…</code> is HMAC-SHA256 of
          <code class="text-xs">"&lt;t&gt;." + raw body</code> (reject a <code class="text-xs">t</code> older than 5 minutes).
          <span
            v-if="webhook.callback_secret_hint"
            class="ml-1"
          >Current: <code class="text-xs">{{ webhook.callback_secret_hint }}</code></span>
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
            :id="`webhook-event-${event.key}`"
            :key="event.key"
            :model-value="form.events.includes(event.key)"
            :label="event.label"
            @update:model-value="toggle('events', event.key, $event)"
          />
        </div>
      </UFormField>

      <!-- Which runs -->
      <UFormField
        label="Runs"
        name="sources"
        description="Only runs started directly (not a step's or a delegated run), from:"
      >
        <div
          class="grid grid-cols-2 gap-2"
          data-testid="callback-sources"
        >
          <UCheckbox
            v-for="source in SOURCES"
            :id="`webhook-source-${source.key}`"
            :key="source.key"
            :model-value="form.sources.includes(source.key)"
            :label="source.label"
            @update:model-value="toggle('sources', source.key, $event)"
          />
        </div>
      </UFormField>

      <div class="text-xs">
        <UButton
          size="xs"
          variant="link"
          class="px-0"
          :icon="showVerify ? 'i-lucide-chevron-up' : 'i-lucide-chevron-down'"
          @click="showVerify = !showVerify"
        >
          How to verify a request
        </UButton>
        <div
          v-if="showVerify"
          class="mt-2 space-y-2 text-muted"
          data-testid="callback-verify"
        >
          <p>
            Each request carries <code>X-AgentForge-Delivery</code> (the same on every retry — use it to skip duplicates)
            and, with a signing secret, <code>X-AgentForge-Signature</code>. Failed deliveries (5xx, timeouts) are retried
            after 1 min, 5 min, 30 min, 2 h and 6 h. Answer with a 2xx quickly.
          </p>
          <p class="font-medium text-default">
            Python
          </p>
          <pre class="rounded bg-elevated/60 p-2 overflow-x-auto">{{ VERIFY_PYTHON }}</pre>
          <p class="font-medium text-default">
            Node.js
          </p>
          <pre class="rounded bg-elevated/60 p-2 overflow-x-auto">{{ VERIFY_NODE }}</pre>
        </div>
      </div>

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

    <!-- Test Result Panel -->
    <Transition
      enter-active-class="transition duration-200 ease-out"
      enter-from-class="opacity-0 -translate-y-1"
      enter-to-class="opacity-100 translate-y-0"
      leave-active-class="transition duration-150 ease-in"
      leave-from-class="opacity-100 translate-y-0"
      leave-to-class="opacity-0 -translate-y-1"
    >
      <div
        v-if="testResult"
        class="rounded-xl border bg-white dark:bg-gray-900 overflow-hidden"
        :class="isDelivered
          ? 'border-emerald-300 dark:border-emerald-800'
          : 'border-red-300 dark:border-red-800'"
      >
        <!-- Header -->
        <div
          class="flex items-center justify-between px-4 py-3"
          :class="isDelivered
            ? 'bg-emerald-50 dark:bg-emerald-950/30'
            : 'bg-red-50 dark:bg-red-950/30'"
        >
          <div class="flex items-center gap-2.5">
            <div
              class="flex items-center justify-center size-7 rounded-lg"
              :class="isDelivered
                ? 'bg-emerald-100 dark:bg-emerald-900/50'
                : 'bg-red-100 dark:bg-red-900/50'"
            >
              <UIcon
                :name="isDelivered ? 'i-lucide-check' : 'i-lucide-x'"
                class="size-4"
                :class="isDelivered
                  ? 'text-emerald-600 dark:text-emerald-400'
                  : 'text-red-500'"
              />
            </div>
            <div>
              <p class="text-sm font-semibold">
                {{ isDelivered ? 'Test Delivered' : 'Test Failed' }}
              </p>
              <p class="text-xs text-muted">
                {{ isDelivered ? 'Your endpoint responded successfully' : (testResult.error ?? 'Endpoint returned an error') }}
              </p>
            </div>
          </div>
          <UButton
            icon="i-lucide-x"
            size="xs"
            color="neutral"
            variant="ghost"
            @click="dismissResult"
          />
        </div>

        <!-- Metrics -->
        <div class="px-4 py-3 grid grid-cols-3 gap-3 border-b border-default">
          <div>
            <p class="text-xs text-muted">
              Status Code
            </p>
            <p class="text-sm font-medium mt-0.5">
              <UBadge
                v-if="testResult.status_code"
                :color="isDelivered ? 'success' : 'error'"
                variant="subtle"
                size="xs"
              >
                {{ testResult.status_code }}
              </UBadge>
              <span
                v-else
                class="text-muted"
              >N/A</span>
            </p>
          </div>
          <div>
            <p class="text-xs text-muted">
              Duration
            </p>
            <p class="text-sm font-medium mt-0.5">
              {{ testResult.duration_ms }}ms
            </p>
          </div>
          <div>
            <p class="text-xs text-muted">
              Signature
            </p>
            <p class="text-sm mt-0.5">
              <UBadge
                :color="testResult.has_signature ? 'success' : 'neutral'"
                :variant="testResult.has_signature ? 'subtle' : 'outline'"
                size="xs"
              >
                {{ testResult.has_signature ? 'Signed' : 'Unsigned' }}
              </UBadge>
            </p>
          </div>
        </div>

        <!-- Expandable sections -->
        <div class="divide-y divide-default">
          <!-- Request Payload -->
          <div class="px-4 py-3">
            <button
              type="button"
              class="flex items-center gap-1.5 text-xs font-medium text-muted hover:text-default transition-colors w-full"
              @click="showPayload = !showPayload"
            >
              <UIcon
                name="i-lucide-chevron-right"
                class="size-3.5 transition-transform"
                :class="{ 'rotate-90': showPayload }"
              />
              Request Payload
            </button>
            <Transition v-bind="COLLAPSE_TRANSITION">
              <pre
                v-if="showPayload && testResult.request_payload"
                class="mt-2 p-3 rounded-lg bg-gray-50 dark:bg-gray-800/50 text-xs text-muted overflow-x-auto"
              >{{ formattedPayload }}</pre>
            </Transition>
          </div>

          <!-- Response Body -->
          <div
            v-if="testResult.response_body"
            class="px-4 py-3"
          >
            <button
              type="button"
              class="flex items-center gap-1.5 text-xs font-medium text-muted hover:text-default transition-colors w-full"
              @click="showResponse = !showResponse"
            >
              <UIcon
                name="i-lucide-chevron-right"
                class="size-3.5 transition-transform"
                :class="{ 'rotate-90': showResponse }"
              />
              Response Body
              <span
                v-if="testResult.response_body.length >= 500"
                class="text-[10px] text-muted ml-auto"
              >(truncated)</span>
            </button>
            <Transition v-bind="COLLAPSE_TRANSITION">
              <pre
                v-if="showResponse"
                class="mt-2 p-3 rounded-lg bg-gray-50 dark:bg-gray-800/50 text-xs text-muted overflow-x-auto"
              >{{ testResult.response_body }}</pre>
            </Transition>
          </div>
        </div>
      </div>
    </Transition>
  </div>
</template>
