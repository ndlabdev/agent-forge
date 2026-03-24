<script setup lang="ts">
import { useWebhookQuery } from '~/queries/useWebhooks'
import { useUserQuery } from '~/queries/useUser'

const props = defineProps<{ agentId: string }>()

// ── Tier gate ───────────────────────────────────────────────
const { data: userData } = useUserQuery()
const userTier = computed(() => userData.value?.data?.tier ?? 'free')
const tierBlocked = computed(() => userTier.value === 'free')

const { data, isLoading } = useWebhookQuery(() => props.agentId)
const webhook = computed(() => data.value?.data)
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

    <template v-else-if="webhook">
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
  </div>
</template>
