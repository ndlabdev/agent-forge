<script setup lang="ts">
import { useWebhookQuery } from '~/queries/useWebhooks'

const props = defineProps<{ agentId: string }>()

const { data, isLoading } = useWebhookQuery(() => props.agentId)
const webhook = computed(() => data.value?.data)
</script>

<template>
  <div class="space-y-4 pb-2">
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
