<script setup lang="ts">
import { useAdminWebhookDetailQuery } from '~/queries/useAdmin'

const props = defineProps<{
  open: boolean
  webhookId: string | null
}>()

defineEmits<{
  close: []
}>()

const { data, isLoading } = useAdminWebhookDetailQuery(
  computed(() => props.webhookId ?? '')
)
const webhook = computed(() => data.value?.data)

const infoItems = computed(() => {
  if (!webhook.value) return []
  return [
    { label: 'Agent', value: webhook.value.agent_name },
    { label: 'Owner', value: webhook.value.owner_email },
    { label: 'Status', value: webhook.value.is_active ? 'Active' : 'Inactive' },
    { label: 'Total Triggers', value: formatNumber(webhook.value.total_triggers) },
    { label: 'Recent Failures (7d)', value: String(webhook.value.recent_failures) },
    { label: 'Secret Hint', value: webhook.value.callback_secret_hint || '-' },
    { label: 'Last Triggered', value: webhook.value.last_triggered_at ? formatDateTimeFull(webhook.value.last_triggered_at) : 'Never' },
    { label: 'Last Callback', value: webhook.value.last_callback_at ? formatDateTimeFull(webhook.value.last_callback_at) : 'Never' },
    { label: 'Created', value: formatDateTimeFull(webhook.value.created_at) },
    { label: 'Updated', value: webhook.value.updated_at ? formatDateTimeFull(webhook.value.updated_at) : '-' }
  ]
})
</script>

<template>
  <UModal
    :open="open"
    @close="$emit('close')"
  >
    <template #header>
      <div class="flex items-center gap-2">
        <h3 class="text-base font-semibold truncate">
          {{ webhook ? `Webhook for ${webhook.agent_name}` : 'Webhook Details' }}
        </h3>
        <UBadge
          v-if="webhook"
          :color="webhook.is_active ? 'success' : 'error'"
          variant="subtle"
          size="xs"
        >
          {{ webhook.is_active ? 'Active' : 'Inactive' }}
        </UBadge>
      </div>
    </template>

    <template #body>
      <div
        v-if="isLoading"
        class="space-y-3"
      >
        <USkeleton
          v-for="i in 6"
          :key="i"
          class="h-5 rounded"
        />
      </div>

      <div
        v-else-if="webhook"
        class="space-y-4"
      >
        <!-- Info grid -->
        <div class="grid grid-cols-2 gap-x-4 gap-y-2">
          <div
            v-for="item in infoItems"
            :key="item.label"
          >
            <p class="text-xs text-muted">
              {{ item.label }}
            </p>
            <p class="text-sm font-medium truncate">
              {{ item.value }}
            </p>
          </div>
        </div>

        <!-- Callback URL -->
        <div v-if="webhook.callback_url">
          <p class="text-xs text-muted mb-1">
            Callback URL
          </p>
          <div class="rounded-lg bg-muted/30 p-3 text-sm break-all">
            {{ webhook.callback_url }}
          </div>
        </div>

        <!-- Events -->
        <div v-if="webhook.events && webhook.events.length > 0">
          <p class="text-xs text-muted mb-1">
            Events ({{ webhook.events.length }})
          </p>
          <div class="flex flex-wrap gap-1.5">
            <UBadge
              v-for="event in webhook.events"
              :key="event"
              color="neutral"
              variant="subtle"
              size="xs"
            >
              {{ event }}
            </UBadge>
          </div>
        </div>
      </div>
    </template>

    <template #footer>
      <div class="flex justify-end">
        <UButton
          color="neutral"
          variant="outline"
          @click="$emit('close')"
        >
          Close
        </UButton>
      </div>
    </template>
  </UModal>
</template>
