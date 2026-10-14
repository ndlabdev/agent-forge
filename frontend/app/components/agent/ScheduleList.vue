<script setup lang="ts">
import type { ScheduleOut, ScheduleSkipReason } from '~/types/schedule'
import {
  useSchedulesQuery,
  useDeleteScheduleMutation,
  useToggleScheduleMutation,
  useRunScheduleNowMutation
} from '~/queries/useSchedules'
import { cronToLabel } from '~/utils/cron'

const props = defineProps<{ agentId: string }>()

const toast = useToast()
const { data, isLoading } = useSchedulesQuery(() => props.agentId)
const schedules = computed(() => data.value?.data ?? [])

const deleteMutation = useDeleteScheduleMutation(() => props.agentId)
const toggleMutation = useToggleScheduleMutation(() => props.agentId)
const runNow = useRunScheduleNowMutation(() => props.agentId)
// Which row is busy (each row shows its own spinner).
const busy = ref<string | null>(null)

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
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to delete schedule.'), color: 'error' })
  }
}

async function onToggle(schedule: ScheduleOut) {
  busy.value = schedule.id
  try {
    await toggleMutation.mutateAsync({ scheduleId: schedule.id, isActive: !schedule.is_active })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to change the schedule.'), color: 'error' })
  } finally {
    busy.value = null
  }
}

async function onRunNow(schedule: ScheduleOut) {
  busy.value = schedule.id
  try {
    const res = await runNow.mutateAsync(schedule.id)
    toast.add({
      title: 'Run started',
      description: 'The schedule\'s next time is unchanged.',
      color: 'success',
      actions: [{ label: 'Open run', onClick: () => { navigateTo(`/runs/${res.data.id}`) } }]
    })
  } catch (err: unknown) {
    toast.add({ title: 'Could not start the run', description: getErrorMessage(err), color: 'error' })
  } finally {
    busy.value = null
  }
}

// The viewer's time zone: a schedule in another one also shows its next time in theirs.
const viewerTz = Intl.DateTimeFormat().resolvedOptions().timeZone

function whenIn(iso: string, tz: string): string {
  return new Date(iso).toLocaleString(undefined, { timeZone: tz, weekday: 'short', hour: '2-digit', minute: '2-digit' })
}

const STATUS: Record<string, { label: string, cls: string, icon: string }> = {
  success: { label: 'Last run succeeded', cls: 'text-success', icon: 'i-lucide-circle-check' },
  error: { label: 'Last run failed', cls: 'text-error', icon: 'i-lucide-circle-x' },
  timeout: { label: 'Last run timed out', cls: 'text-warning', icon: 'i-lucide-clock-alert' }
}

const SKIP_WORDS: Record<ScheduleSkipReason, string> = {
  credits: 'not enough credits',
  concurrency: 'all of your plan\'s runs at once were in use',
  still_running: 'its previous run hadn\'t finished',
  late: 'it couldn\'t start in time'
}

// Skipped since its last run (a skip after the latest run start).
function recentSkip(s: ScheduleOut): string | null {
  if (!s.last_skipped_at || !s.last_skip_reason) return null
  if (s.last_run_at && new Date(s.last_run_at) > new Date(s.last_skipped_at)) return null
  return `Skipped ${formatTimeAgo(s.last_skipped_at)}: ${SKIP_WORDS[s.last_skip_reason]}.`
}

function pausedWhy(s: ScheduleOut): string | null {
  if (s.is_active || !s.paused_reason) return null
  if (s.paused_reason === 'failures') return `Paused after ${s.consecutive_failures} failed runs in a row. ${s.paused_detail ?? ''}`
  return s.paused_detail || 'Paused: you no longer have access to this agent.'
}
</script>

<template>
  <div>
    <div class="flex items-center justify-between gap-3 mb-4">
      <p class="text-sm text-muted">
        Runs this agent at set times. After 5 failed runs in a row a schedule pauses itself and tells you.
      </p>
      <UButton
        icon="i-lucide-plus"
        size="sm"
        :disabled="schedules.filter(s => !s.owner_name).length >= 5"
        @click="openCreate"
      >
        Add Schedule
      </UButton>
    </div>

    <div
      v-if="isLoading"
      class="space-y-3"
    >
      <USkeleton
        v-for="i in 2"
        :key="i"
        class="h-24 rounded-xl"
      />
    </div>

    <div
      v-else-if="schedules.length === 0"
      class="rounded-xl border border-default bg-elevated/30 py-10 flex flex-col items-center justify-center gap-3"
    >
      <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-elevated">
        <UIcon
          name="i-lucide-calendar-clock"
          class="w-6 h-6 text-muted"
        />
      </div>
      <p class="text-sm text-muted">
        No schedules yet. Create one to automate this agent.
      </p>
    </div>

    <div
      v-else
      class="space-y-3"
    >
      <div
        v-for="schedule in schedules"
        :key="schedule.id"
        class="rounded-xl border border-default bg-default p-4 space-y-2"
        data-testid="schedule-card"
      >
        <div class="flex items-start justify-between gap-3">
          <div class="flex-1 min-w-0 space-y-1">
            <div class="flex flex-wrap items-center gap-2">
              <span class="text-sm font-semibold truncate">{{ schedule.name || cronToLabel(schedule.cron_expression) }}</span>
              <UBadge
                :color="schedule.is_active ? 'success' : schedule.paused_reason ? 'warning' : 'neutral'"
                variant="subtle"
                size="xs"
              >
                {{ schedule.is_active ? 'Active' : 'Paused' }}
              </UBadge>
              <UBadge
                v-if="schedule.deliver === 'email'"
                color="info"
                variant="subtle"
                size="xs"
                icon="i-lucide-mail"
              >
                {{ schedule.deliver_on === 'failure' ? 'Emails failures' : 'Emails results' }}
              </UBadge>
              <UBadge
                v-if="schedule.owner_name"
                color="neutral"
                variant="outline"
                size="xs"
              >
                by {{ schedule.owner_name }}
              </UBadge>
            </div>
            <p class="text-xs text-muted">
              <template v-if="schedule.name">
                {{ cronToLabel(schedule.cron_expression) }} ·
              </template>{{ schedule.timezone }}
            </p>
            <p class="text-sm text-muted line-clamp-2">
              {{ schedule.task_description }}
            </p>
          </div>

          <div class="flex items-center gap-1 shrink-0">
            <UButton
              v-if="!schedule.owner_name"
              icon="i-lucide-play"
              size="xs"
              color="neutral"
              variant="ghost"
              aria-label="Run now"
              title="Run now"
              :loading="busy === schedule.id && runNow.isPending.value"
              data-testid="schedule-run-now"
              @click="onRunNow(schedule)"
            />
            <UButton
              v-if="schedule.is_active || !schedule.owner_name"
              :icon="schedule.is_active ? 'i-lucide-pause' : 'i-lucide-rotate-ccw'"
              size="xs"
              color="neutral"
              variant="ghost"
              :aria-label="schedule.is_active ? 'Pause' : 'Resume'"
              :title="schedule.is_active ? 'Pause' : 'Resume'"
              :loading="busy === schedule.id && toggleMutation.isPending.value"
              data-testid="schedule-toggle"
              @click="onToggle(schedule)"
            />
            <UButton
              v-if="!schedule.owner_name"
              icon="i-lucide-pencil"
              size="xs"
              color="neutral"
              variant="ghost"
              aria-label="Edit"
              data-testid="schedule-edit"
              @click="openEdit(schedule)"
            />
            <UButton
              icon="i-lucide-trash-2"
              size="xs"
              color="error"
              variant="ghost"
              aria-label="Delete"
              @click="askDelete(schedule.id)"
            />
          </div>
        </div>

        <!-- Paused by the system: why, and what to do -->
        <div
          v-if="pausedWhy(schedule)"
          class="rounded-md bg-warning/10 px-3 py-2 text-xs text-amber-700 dark:text-amber-300"
          data-testid="schedule-paused"
        >
          {{ pausedWhy(schedule) }}
          <template v-if="!schedule.owner_name">
            Fix the cause, then resume it.
          </template>
        </div>
        <p
          v-else-if="recentSkip(schedule)"
          class="text-xs text-amber-700 dark:text-amber-300"
          data-testid="schedule-skipped"
        >
          {{ recentSkip(schedule) }}
        </p>

        <div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
          <span
            v-if="schedule.is_active && schedule.next_run_at"
            data-testid="schedule-next"
          >
            Next: {{ whenIn(schedule.next_run_at, schedule.timezone) }} ({{ formatTimeAgo(schedule.next_run_at) }})<template v-if="viewerTz !== schedule.timezone"> · {{ whenIn(schedule.next_run_at, viewerTz) }} your time</template>
          </span>
          <NuxtLink
            v-if="schedule.last_run_id && schedule.last_status && STATUS[schedule.last_status]"
            :to="`/runs/${schedule.last_run_id}`"
            class="inline-flex items-center gap-1 hover:underline"
            :class="STATUS[schedule.last_status]!.cls"
            data-testid="schedule-last"
          >
            <UIcon
              :name="STATUS[schedule.last_status]!.icon"
              class="size-3.5"
            />
            {{ STATUS[schedule.last_status]!.label }}<template v-if="schedule.last_run_at"> · {{ formatTimeAgo(schedule.last_run_at) }}</template>
          </NuxtLink>
          <NuxtLink
            v-if="schedule.total_runs"
            :to="{ path: '/runs', query: { schedule: schedule.id } }"
            class="hover:underline"
            data-testid="schedule-runs"
          >
            {{ schedule.total_runs }} run{{ schedule.total_runs !== 1 ? 's' : '' }} →
          </NuxtLink>
        </div>
      </div>
    </div>

    <AgentScheduleModal
      :open="showModal"
      :agent-id="agentId"
      :schedule="editingSchedule"
      @close="showModal = false"
      @saved="showModal = false"
    />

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
