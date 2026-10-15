<script setup lang="ts">
import { useWebhookQuery, useEnableWebhookMutation, useUpdateWebhookMutation } from '~/queries/useWebhooks'
import { useUserQuery } from '~/queries/useUser'

const props = defineProps<{ agentId: string }>()

// ── Tier gate ───────────────────────────────────────────────
const { data: userData } = useUserQuery()
const userTier = computed(() => userData.value?.data?.tier ?? 'free')
const tierBlocked = computed(() => userTier.value === 'free')

const { data, isLoading } = useWebhookQuery(() => props.agentId)
const webhook = computed(() => data.value?.data ?? null)

// Nothing exists until it is enabled: no trigger URL anyone could call.
const toast = useToast()
const enable = useEnableWebhookMutation(() => props.agentId)
// On / off for the webhook as a whole: its trigger URL and its callbacks.
const update = useUpdateWebhookMutation(() => props.agentId)
async function setActive(on: boolean) {
  try {
    if (on) await enable.mutateAsync()
    else await update.mutateAsync({ is_active: false })
  } catch (err: unknown) {
    toast.add({ title: 'Could not change the webhook', description: getErrorMessage(err), color: 'error' })
  }
}

// The trigger URL is shown once, right after it is made (components/agent/webhook/TriggerUrl.vue).
const shownUrl = useState<string | null>(`webhook-url-${props.agentId}`, () => null)
async function onEnable() {
  try {
    const res = await enable.mutateAsync()
    if (res.data?.trigger_url) shownUrl.value = res.data.trigger_url
  } catch (err: unknown) {
    toast.add({ title: 'Could not enable the webhook', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <!-- Tier gate: Pro+ required -->
  <div
    v-if="tierBlocked"
    class="flex flex-col items-center justify-center gap-3 rounded-xl border border-default bg-muted/20 p-8 text-center"
  >
    <UIcon
      name="i-lucide-lock"
      class="size-8 text-muted"
    />
    <div>
      <p class="text-sm font-semibold">
        Upgrade to Pro
      </p>
      <p class="text-xs text-muted mt-1">
        Get notified when agent runs complete via webhook callbacks.
      </p>
    </div>
    <UButton
      to="/settings/billing"
      size="sm"
      color="primary"
    >
      View Plans
    </UButton>
  </div>

  <div
    v-else
    class="space-y-4 pb-2"
  >
    <!-- Loading -->
    <div
      v-if="isLoading"
      class="space-y-4"
    >
      <USkeleton class="h-48 rounded-xl" />
      <USkeleton class="h-64 rounded-xl" />
    </div>

    <div
      v-else-if="!webhook"
      class="flex flex-col items-center gap-3 rounded-xl border border-default p-8 text-center"
      data-testid="webhook-enable-card"
    >
      <UIcon
        name="i-lucide-webhook"
        class="size-8 text-muted"
      />
      <div class="max-w-md space-y-1">
        <p class="text-sm font-semibold">
          Webhook is off
        </p>
        <p class="text-xs text-muted">
          Enable it to get a secret URL that starts this agent (from Zapier, Make, n8n, a form or CI),
          and to have each run's result posted to a URL of yours.
        </p>
      </div>
      <UButton
        icon="i-lucide-power"
        :loading="enable.isPending.value"
        data-testid="webhook-enable"
        @click="onEnable"
      >
        Enable webhook
      </UButton>
    </div>

    <template v-else>
      <div
        class="flex items-center justify-between gap-3 rounded-xl border border-default p-4"
        data-testid="webhook-active"
      >
        <div>
          <p class="text-sm font-semibold">
            Webhook {{ webhook.is_active ? 'on' : 'off' }}
          </p>
          <p class="text-xs text-muted">
            Off: the trigger URL starts nothing and no callbacks are sent. Its URL and settings are kept.
          </p>
        </div>
        <USwitch
          :model-value="webhook.is_active"
          :loading="enable.isPending.value || update.isPending.value"
          aria-label="Webhook on"
          @update:model-value="setActive(Boolean($event))"
        />
      </div>
      <AgentWebhookTriggerUrl
        :webhook="webhook"
        :agent-id="agentId"
      />

      <AgentWebhookCallbackForm
        :webhook="webhook"
        :agent-id="agentId"
      />

      <AgentWebhookDeliveries :agent-id="agentId" />
    </template>

    <!-- For the organization's owner, whether or not they use a webhook themselves -->
    <AgentWebhookMemberWebhooks
      v-if="!isLoading"
      :agent-id="agentId"
    />
  </div>
</template>
