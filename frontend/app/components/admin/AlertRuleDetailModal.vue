<script setup lang="ts">
import { useAdminAlertRuleDetailQuery } from '~/queries/useAdmin'

const props = defineProps<{
  open: boolean
  ruleId: string | null
}>()

defineEmits<{
  close: []
}>()

const { data, isLoading } = useAdminAlertRuleDetailQuery(
  computed(() => props.ruleId ?? '')
)
const rule = computed(() => data.value?.data)

const infoItems = computed(() => {
  if (!rule.value) return []
  return [
    { label: 'Owner', value: rule.value.owner_email },
    { label: 'Agent', value: rule.value.agent_name || 'All agents' },
    { label: 'Metric', value: rule.value.metric },
    { label: 'Condition', value: `${rule.value.operator} ${rule.value.threshold}` },
    { label: 'Window', value: `${rule.value.window_minutes} min` },
    { label: 'Cooldown', value: `${rule.value.cooldown_minutes} min` },
    { label: 'Status', value: rule.value.is_active ? 'Active' : 'Inactive' },
    { label: 'In-App Alerts', value: rule.value.channel_in_app ? 'Enabled' : 'Disabled' },
    { label: 'Email Alerts', value: rule.value.channel_email ? 'Enabled' : 'Disabled' },
    { label: 'Last Triggered', value: rule.value.last_triggered_at ? formatDateTimeFull(rule.value.last_triggered_at) : 'Never' },
    { label: 'Created', value: formatDateTimeFull(rule.value.created_at) },
    { label: 'Updated', value: rule.value.updated_at ? formatDateTimeFull(rule.value.updated_at) : '-' }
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
          {{ rule?.name || 'Alert Rule Details' }}
        </h3>
        <UBadge
          v-if="rule"
          :color="rule.is_active ? 'success' : 'neutral'"
          variant="subtle"
          size="xs"
        >
          {{ rule.is_active ? 'Active' : 'Inactive' }}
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
        v-else-if="rule"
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
