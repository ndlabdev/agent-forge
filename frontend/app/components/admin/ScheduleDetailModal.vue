<script setup lang="ts">
import { useAdminScheduleDetailQuery } from '~/queries/useAdmin'

const props = defineProps<{
  open: boolean
  scheduleId: string | null
}>()

defineEmits<{
  close: []
}>()

const { data, isLoading } = useAdminScheduleDetailQuery(
  computed(() => props.scheduleId ?? '')
)
const schedule = computed(() => data.value?.data)

const infoItems = computed(() => {
  if (!schedule.value) return []
  return [
    { label: 'Agent', value: schedule.value.agent_name },
    { label: 'Owner', value: schedule.value.owner_email },
    { label: 'Cron', value: schedule.value.cron_expression },
    { label: 'Timezone', value: schedule.value.timezone },
    { label: 'Status', value: schedule.value.is_active ? 'Active' : 'Inactive' },
    { label: 'Total Runs', value: formatNumber(schedule.value.total_runs) },
    { label: 'Next Run', value: schedule.value.next_run_at ? formatDateTimeFull(schedule.value.next_run_at) : '-' },
    { label: 'Last Run', value: schedule.value.last_run_at ? formatDateTimeFull(schedule.value.last_run_at) : 'Never' },
    { label: 'Created', value: formatDateTimeFull(schedule.value.created_at) },
    { label: 'Updated', value: schedule.value.updated_at ? formatDateTimeFull(schedule.value.updated_at) : '-' }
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
          {{ schedule ? `Schedule for ${schedule.agent_name}` : 'Schedule Details' }}
        </h3>
        <UBadge
          v-if="schedule"
          :color="schedule.is_active ? 'success' : 'error'"
          variant="subtle"
          size="xs"
        >
          {{ schedule.is_active ? 'Active' : 'Inactive' }}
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
        v-else-if="schedule"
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

        <!-- Task Description -->
        <div v-if="schedule.task_description">
          <p class="text-xs text-muted mb-1">
            Task Description
          </p>
          <div class="rounded-lg bg-muted/30 p-3 text-sm whitespace-pre-wrap break-words max-h-40 overflow-y-auto">
            {{ schedule.task_description }}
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
