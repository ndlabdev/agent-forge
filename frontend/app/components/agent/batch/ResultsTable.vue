<script setup lang="ts">
import type { BatchItemStatus, BatchRun } from '~/types/batch-run'
import { BATCH_STOP_REASONS, BATCH_STATUS_COLORS, BATCH_ITEM_STATUS_COLORS } from '~/utils/constants'
import { useBatchItemsQuery } from '~/queries/useBatchRuns'
import { NuxtLink } from '#components'

// One batch: where it stands, what can be done with it, and its tasks a page
// at a time (each links to its run, which has the whole result).
const props = defineProps<{
  batch: BatchRun
  /** An action is under way: its buttons wait. */
  busy?: boolean
}>()

const emit = defineEmits<{
  cancel: []
  resume: []
  retry: []
  remove: []
  export: [format: 'csv' | 'json']
}>()

const active = computed(() => props.batch.status === 'pending' || props.batch.status === 'running')
// A cancelled batch stays open until its last running tasks end.
const settling = computed(() => props.batch.status === 'cancelled' && !props.batch.completed_at)
const done = computed(() => props.batch.completed_count + props.batch.failed_count + props.batch.cancelled_count)
const progress = computed(() => props.batch.total_count ? Math.round(done.value / props.batch.total_count * 100) : 0)
const canRetry = computed(() => props.batch.failed_count > 0
  && (props.batch.status === 'completed' || props.batch.status === 'stopped'))

// ('all', not an empty value: the select reads an empty value as "cleared".)
const filter = ref<BatchItemStatus | 'all'>('all')
const filters = [
  { label: 'All tasks', value: 'all' },
  { label: 'Succeeded', value: 'success' },
  { label: 'Failed', value: 'error' },
  { label: 'Timed out', value: 'timeout' },
  { label: 'Running', value: 'running' },
  { label: 'Pending', value: 'pending' },
  { label: 'Cancelled', value: 'cancelled' }
]

const { data, isLoading, hasNextPage, fetchNextPage, isFetchingNextPage, refetch } = useBatchItemsQuery(
  () => props.batch.id, () => filter.value === 'all' ? '' : filter.value)
const items = computed(() => data.value?.pages.flatMap(page => page.data) ?? [])

// The tasks change as long as the batch does: whenever its counters move, look again.
watch(() => [props.batch.completed_count, props.batch.failed_count, props.batch.cancelled_count, props.batch.status],
  () => { refetch() })

const confirming = ref<'retry' | 'remove' | null>(null)
const CONFIRM = {
  retry: {
    title: 'Run the failed tasks again?',
    subtitle: 'Their earlier runs stay in your history',
    label: 'Run again',
    color: 'primary' as const
  },
  remove: {
    title: 'Delete this batch?',
    subtitle: 'This action cannot be undone',
    label: 'Delete',
    color: 'error' as const
  }
}
const confirmText = computed(() => confirming.value === 'retry'
  ? `${props.batch.failed_count} task${props.batch.failed_count === 1 ? '' : 's'} will run again, each as a new run that is charged like any other.`
  : 'The batch, its tasks and the rows they were made from are removed. The runs it made stay in your run history.')

function onConfirmed() {
  const what = confirming.value
  confirming.value = null
  if (what === 'retry') emit('retry')
  else if (what === 'remove') emit('remove')
}

const exportItems = [[
  { label: 'CSV — opens in a spreadsheet', icon: 'i-lucide-file-spreadsheet', onSelect: () => emit('export', 'csv') },
  { label: 'JSON', icon: 'i-lucide-braces', onSelect: () => emit('export', 'json') }
]]
</script>

<template>
  <div
    class="space-y-4"
    data-testid="batch-results"
  >
    <div class="rounded-xl border border-default bg-default p-4 sm:p-5">
      <div class="flex items-start justify-between gap-3 flex-wrap">
        <div class="min-w-0">
          <div class="flex items-center gap-2">
            <span class="text-sm font-semibold tabular-nums">{{ batch.total_count }} tasks</span>
            <UBadge
              :color="BATCH_STATUS_COLORS[batch.status]"
              variant="subtle"
              size="xs"
              data-testid="batch-status"
            >
              {{ batch.status }}
            </UBadge>
          </div>
          <p
            class="text-xs text-muted mt-1 tabular-nums"
            data-testid="batch-counts"
          >
            {{ batch.completed_count }} succeeded · {{ batch.failed_count }} failed
            <span v-if="batch.cancelled_count"> · {{ batch.cancelled_count }} cancelled</span>
            · {{ batch.concurrency }} at once
          </p>
        </div>

        <div class="flex items-center gap-2 flex-wrap">
          <UButton
            v-if="active"
            size="xs"
            color="error"
            variant="soft"
            icon="i-lucide-square"
            :loading="busy"
            @click="emit('cancel')"
          >
            Cancel
          </UButton>
          <UButton
            v-if="batch.status === 'stopped'"
            size="xs"
            icon="i-lucide-play"
            :loading="busy"
            @click="emit('resume')"
          >
            Resume
          </UButton>
          <UButton
            v-if="canRetry"
            size="xs"
            color="neutral"
            variant="outline"
            icon="i-lucide-rotate-ccw"
            :loading="busy"
            @click="confirming = 'retry'"
          >
            Retry failed ({{ batch.failed_count }})
          </UButton>
          <UDropdownMenu :items="exportItems">
            <UButton
              size="xs"
              color="neutral"
              variant="outline"
              icon="i-lucide-download"
              trailing-icon="i-lucide-chevron-down"
            >
              Export
            </UButton>
          </UDropdownMenu>
          <UButton
            v-if="!active && !settling"
            size="xs"
            color="error"
            variant="ghost"
            icon="i-lucide-trash-2"
            aria-label="Delete batch"
            :disabled="busy"
            @click="confirming = 'remove'"
          />
        </div>
      </div>

      <p
        v-if="batch.status === 'stopped' && batch.stop_reason"
        class="mt-2 text-xs text-warning"
        data-testid="batch-stop-reason"
      >
        {{ BATCH_STOP_REASONS[batch.stop_reason] ?? batch.stop_reason }}
      </p>
      <p
        v-if="settling"
        class="mt-2 text-xs text-muted"
      >
        Cancelled — the tasks that were already running are finishing.
      </p>

      <div
        v-if="active || settling"
        class="mt-3 h-1.5 rounded-full bg-muted/30 overflow-hidden"
      >
        <div
          class="h-full bg-primary rounded-full transition-all duration-500"
          :style="{ width: `${progress}%` }"
        />
      </div>

      <p
        v-if="batch.task_template"
        class="mt-3 text-xs text-muted break-words"
      >
        <span class="font-medium">Template:</span> {{ batch.task_template }}
      </p>
    </div>

    <div class="rounded-xl border border-default bg-default overflow-hidden">
      <div class="flex items-center justify-between gap-3 px-4 py-2 border-b border-default">
        <span class="text-xs font-medium text-muted">Tasks</span>
        <USelect
          v-model="filter"
          :items="filters"
          value-key="value"
          size="xs"
          class="w-36"
          aria-label="Show tasks"
        />
      </div>

      <div
        v-if="isLoading"
        class="p-4"
      >
        <USkeleton class="h-24 w-full" />
      </div>
      <p
        v-else-if="!items.length"
        class="text-sm text-muted text-center py-8"
      >
        No tasks {{ filter === 'all' ? 'yet' : 'in this state' }}.
      </p>
      <ul
        v-else
        class="divide-y divide-default"
      >
        <li
          v-for="item in items"
          :key="item.id"
          :data-status="item.status"
        >
          <component
            :is="item.run_id ? NuxtLink : 'div'"
            :to="item.run_id ? `/runs/${item.run_id}` : undefined"
            class="flex items-start gap-3 px-4 py-2.5"
            :class="item.run_id ? 'hover:bg-elevated/50 transition-colors' : ''"
          >
            <span class="text-xs text-muted tabular-nums w-8 shrink-0 pt-0.5">{{ item.position + 1 }}</span>
            <div class="min-w-0 flex-1">
              <p class="text-sm line-clamp-2 break-words">
                {{ item.task }}
              </p>
              <p
                v-if="item.result || item.error"
                class="text-xs mt-1 line-clamp-2 break-words"
                :class="item.error && !item.result ? 'text-error' : 'text-muted'"
              >
                {{ item.result || item.error }}
              </p>
            </div>
            <UBadge
              :color="BATCH_ITEM_STATUS_COLORS[item.status]"
              variant="subtle"
              size="xs"
              class="shrink-0"
            >
              {{ item.status }}
            </UBadge>
          </component>
        </li>
      </ul>

      <div
        v-if="hasNextPage"
        class="flex justify-center p-3 border-t border-default"
      >
        <UButton
          size="xs"
          color="neutral"
          variant="outline"
          :loading="isFetchingNextPage"
          @click="() => { fetchNextPage() }"
        >
          Load more
        </UButton>
      </div>
    </div>

    <CommonConfirmModal
      :open="!!confirming"
      :title="confirming ? CONFIRM[confirming].title : ''"
      :subtitle="confirming ? CONFIRM[confirming].subtitle : ''"
      :description="confirmText"
      :confirm-label="confirming ? CONFIRM[confirming].label : ''"
      :confirm-color="confirming ? CONFIRM[confirming].color : 'primary'"
      @close="confirming = null"
      @confirm="onConfirmed"
    />
  </div>
</template>
