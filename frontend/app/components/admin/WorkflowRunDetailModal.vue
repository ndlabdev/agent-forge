<script setup lang="ts">
import { useAdminWorkflowRunDetailQuery } from '~/queries/useAdmin'
import { STATUS_LABELS } from '~/utils/constants'
import type { BadgeColor } from '~/types/ui'

const props = defineProps<{
  open: boolean
  runId: string | null
}>()

defineEmits<{ close: [] }>()

const { data, isLoading } = useAdminWorkflowRunDetailQuery(
  computed(() => props.runId ?? '')
)
const run = computed(() => data.value?.data)

const STATUS_BADGE_COLORS: Record<string, BadgeColor> = {
  success: 'success',
  error: 'error',
  timeout: 'warning',
  running: 'info',
  pending: 'neutral'
}

function statusColor(s: string): BadgeColor {
  return STATUS_BADGE_COLORS[s] ?? 'neutral'
}

const infoItems = computed(() => {
  if (!run.value) return []
  return [
    { label: 'Workflow', value: run.value.workflow_name || run.value.workflow_id },
    { label: 'Owner', value: run.value.owner_email || '—' },
    { label: 'Progress', value: `Step ${run.value.current_step} / ${run.value.total_steps}` },
    { label: 'Credits', value: `${run.value.total_credits_used} credits` },
    { label: 'Cost', value: formatCost(run.value.total_cost) },
    { label: 'Duration', value: formatDuration(run.value.duration_ms) },
    { label: 'Created', value: formatDateTimeFull(run.value.created_at) },
    { label: 'Completed', value: run.value.completed_at ? formatDateTimeFull(run.value.completed_at) : '—' }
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
        <h3 class="text-base font-semibold">
          Workflow Run
        </h3>
        <UBadge
          v-if="run"
          :color="statusColor(run.status)"
          variant="subtle"
          size="xs"
        >
          {{ STATUS_LABELS[run.status] || run.status }}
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
        v-else-if="run"
        class="space-y-4"
      >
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

        <!-- Input -->
        <div v-if="run.input">
          <p class="text-xs text-muted mb-1">
            Input
          </p>
          <div class="rounded-lg bg-muted/30 p-3 text-sm whitespace-pre-wrap break-words max-h-32 overflow-y-auto">
            {{ run.input }}
          </div>
        </div>

        <!-- Child runs (one per executed step / parallel branch) -->
        <div v-if="run.child_runs.length">
          <p class="text-xs text-muted mb-1">
            Child runs ({{ run.child_runs.length }})
          </p>
          <ul class="rounded-lg bg-muted/30 divide-y divide-default">
            <li
              v-for="child in run.child_runs"
              :key="child.id"
              class="flex items-center gap-2 px-3 py-2 text-sm"
            >
              <UBadge
                :color="statusColor(child.status)"
                variant="subtle"
                size="xs"
              >
                {{ child.status }}
              </UBadge>
              <NuxtLink
                :to="`/runs/${child.id}`"
                class="truncate flex-1 hover:underline"
              >
                {{ child.agent_name || child.agent_id }}
              </NuxtLink>
              <span class="text-xs text-muted shrink-0 tabular-nums">{{ child.credits_used }} cr</span>
            </li>
          </ul>
        </div>

        <!-- Error -->
        <div v-if="run.error_message">
          <p class="text-xs text-muted mb-1">
            Error
          </p>
          <div class="rounded-lg bg-red-50 dark:bg-red-900/20 p-3 text-sm text-red-700 dark:text-red-300 whitespace-pre-wrap break-words max-h-40 overflow-y-auto">
            {{ run.error_message }}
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
