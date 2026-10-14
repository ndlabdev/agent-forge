<script setup lang="ts">
import type { ScheduleOut } from '~/types/schedule'
import {
  useSchedulesQuery,
  useDeleteScheduleMutation,
  useToggleScheduleMutation,
  useReorderSchedulesMutation
} from '~/queries/useSchedules'
import { cronToLabel } from '~/utils/cron'

const props = defineProps<{ agentId: string }>()

const toast = useToast()
const page = ref(1)

const { data, isLoading } = useSchedulesQuery(() => props.agentId, page)
const schedules = computed(() => data.value?.data ?? [])
const total = computed(() => data.value?.meta?.total ?? 0)
const totalPages = computed(() => Math.ceil(total.value / 5))

const deleteMutation = useDeleteScheduleMutation(() => props.agentId)
const toggleMutation = useToggleScheduleMutation(() => props.agentId)
const reorderMutation = useReorderSchedulesMutation(() => props.agentId)

// Modal state
const showModal = ref(false)
const editingSchedule = ref<ScheduleOut | null>(null)

function openCreate() {
  editingSchedule.value = null
  showModal.value = true
}

function openEdit(schedule: ScheduleOut) {
  editingSchedule.value = schedule
  showModal.value = true
}

// Move up/down
function moveUp(idx: number) {
  if (idx <= 0) return
  const ids = schedules.value.map(s => s.id)
  ;[ids[idx - 1], ids[idx]] = [ids[idx]!, ids[idx - 1]!]
  reorderMutation.mutate(ids)
}

function moveDown(idx: number) {
  if (idx >= schedules.value.length - 1) return
  const ids = schedules.value.map(s => s.id)
  ;[ids[idx], ids[idx + 1]] = [ids[idx + 1]!, ids[idx]!]
  reorderMutation.mutate(ids)
}

// Confirm delete
const showConfirm = ref(false)
const deletingId = ref<string | null>(null)

function askDelete(id: string) {
  deletingId.value = id
  showConfirm.value = true
}

async function onConfirmDelete() {
  if (!deletingId.value) return
  showConfirm.value = false
  try {
    await deleteMutation.mutateAsync(deletingId.value)
    toast.add({ title: 'Schedule deleted', color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to delete schedule.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

async function onToggle(schedule: ScheduleOut) {
  try {
    await toggleMutation.mutateAsync({ scheduleId: schedule.id, isActive: !schedule.is_active })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to toggle schedule.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

function cronLabel(expr: string): string {
  return cronToLabel(expr)
}
</script>

<template>
  <div>
    <div class="flex items-center justify-end mb-4">
      <UButton
        icon="i-lucide-plus"
        size="sm"
        @click="openCreate"
      >
        Add Schedule
      </UButton>
    </div>

    <!-- Loading -->
    <div
      v-if="isLoading"
      class="space-y-3"
    >
      <USkeleton
        v-for="i in 2"
        :key="i"
        class="h-20 rounded-xl"
      />
    </div>

    <!-- Empty state -->
    <div
      v-else-if="schedules.length === 0"
      class="rounded-xl border border-gray-200 dark:border-gray-800 bg-gray-50 dark:bg-gray-800/50 py-10 flex flex-col items-center justify-center gap-3"
    >
      <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-gray-100 dark:bg-gray-800">
        <UIcon
          name="i-lucide-calendar-clock"
          class="w-6 h-6 text-muted"
        />
      </div>
      <p class="text-sm text-muted">
        No schedules yet. Create one to automate this agent.
      </p>
    </div>

    <!-- Schedule list -->
    <div
      v-else
      class="space-y-3"
    >
      <div
        v-for="(schedule, idx) in schedules"
        :key="schedule.id"
        class="group rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 transition-shadow hover:shadow-sm"
      >
        <div class="flex items-start justify-between gap-3">
          <!-- Up/Down buttons -->
          <div
            v-if="schedules.length > 1"
            class="flex flex-col gap-0.5 shrink-0"
          >
            <UButton
              icon="i-lucide-chevron-up"
              size="xs"
              color="neutral"
              variant="ghost"
              :disabled="idx === 0 || reorderMutation.isPending.value"
              aria-label="Move up"
              @click="moveUp(idx)"
            />
            <UButton
              icon="i-lucide-chevron-down"
              size="xs"
              color="neutral"
              variant="ghost"
              :disabled="idx === schedules.length - 1 || reorderMutation.isPending.value"
              aria-label="Move down"
              @click="moveDown(idx)"
            />
          </div>

          <div class="flex-1 min-w-0">
            <!-- Cron + status -->
            <div class="flex items-center gap-2 mb-1">
              <UIcon
                name="i-lucide-clock"
                class="w-4 h-4 text-muted shrink-0"
              />
              <span class="text-sm font-medium">{{ cronLabel(schedule.cron_expression) }}</span>
              <UBadge
                :color="schedule.is_active ? 'success' : 'neutral'"
                variant="subtle"
                size="xs"
              >
                {{ schedule.is_active ? 'Active' : 'Paused' }}
              </UBadge>
            </div>

            <!-- Task description -->
            <p class="text-sm text-muted line-clamp-2 ml-6">
              {{ schedule.task_description }}
            </p>

            <!-- Meta -->
            <div class="flex items-center gap-4 mt-2 ml-6 text-xs text-muted">
              <span v-if="schedule.next_run_at && schedule.is_active">
                Next: {{ formatTimeAgo(schedule.next_run_at) }}
              </span>
              <span v-if="schedule.last_run_at">
                Last: {{ formatTimeAgo(schedule.last_run_at) }}
              </span>
              <span>{{ schedule.total_runs }} run{{ schedule.total_runs !== 1 ? 's' : '' }}</span>
              <span>{{ schedule.timezone }}</span>
            </div>
          </div>

          <!-- Actions -->
          <div class="flex items-center gap-1 shrink-0">
            <UButton
              :icon="schedule.is_active ? 'i-lucide-pause' : 'i-lucide-play'"
              size="xs"
              color="neutral"
              variant="ghost"
              :loading="toggleMutation.isPending.value"
              @click="onToggle(schedule)"
            />
            <UButton
              icon="i-lucide-pencil"
              size="xs"
              color="neutral"
              variant="ghost"
              @click="openEdit(schedule)"
            />
            <UButton
              icon="i-lucide-trash-2"
              size="xs"
              color="error"
              variant="ghost"
              @click="askDelete(schedule.id)"
            />
          </div>
        </div>
      </div>

      <!-- Pagination -->
      <div
        v-if="totalPages > 1"
        class="flex justify-center pt-2"
      >
        <UPagination
          v-model:page="page"
          :total="total"
          :items-per-page="5"
          size="sm"
        />
      </div>
    </div>

    <!-- Create/Edit modal -->
    <AgentScheduleModal
      :open="showModal"
      :agent-id="agentId"
      :schedule="editingSchedule"
      @close="showModal = false"
      @saved="showModal = false"
    />

    <!-- Confirm delete dialog -->
    <CommonConfirmModal
      :open="showConfirm"
      title="Delete schedule?"
      description="This schedule will be permanently deleted. Existing runs created by this schedule will not be affected."
      confirm-label="Delete"
      @close="showConfirm = false"
      @confirm="onConfirmDelete"
      @after:leave="deletingId = null"
    />
  </div>
</template>
