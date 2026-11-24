<script setup lang="ts">
import type { BatchItemStatus, BatchRun, BatchRunItem } from '~/types/batch-run'
import { BATCH_STOP_REASONS, BATCH_STATUS_COLORS, BATCH_ITEM_STATUS_COLORS } from '~/utils/constants'
import { useBatchItemsQuery } from '~/queries/useBatchRuns'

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
const done = computed(() => props.batch.completed_count + props.batch.failed_count + props.batch.cancelled_count
  + (props.batch.skipped_count ?? 0))
const progress = computed(() => props.batch.total_count ? Math.round(done.value / props.batch.total_count * 100) : 0)
const canRetry = computed(() => props.batch.failed_count > 0
  && (props.batch.status === 'completed' || props.batch.status === 'stopped'))

// ('all', not an empty value: the select reads an empty value as "cleared".)
const filter = ref<BatchItemStatus | 'empty' | 'all'>('all')
const filters = computed(() => [
  { label: 'All rows', value: 'all' },
  { label: `Needs a look${props.batch.empty_count ? ` (${props.batch.empty_count})` : ''}`, value: 'empty' },
  { label: 'Succeeded', value: 'success' },
  { label: 'Failed', value: 'error' },
  { label: 'Timed out', value: 'timeout' },
  { label: 'Running', value: 'running' },
  { label: 'Pending', value: 'pending' },
  { label: 'Cancelled', value: 'cancelled' },
  { label: 'Skipped (empty)', value: 'skipped' }
])

const { data, isLoading, hasNextPage, fetchNextPage, isFetchingNextPage, refetch } = useBatchItemsQuery(
  () => props.batch.id, () => filter.value === 'all' ? '' : filter.value)
const items = computed(() => data.value?.pages.flatMap(page => page.data) ?? [])

// The table you get back: your columns (or the task, for a plain list), then
// the agent's answer — a column per field of a structured answer, else one.
const sourceColumns = computed(() => props.batch.columns?.length ? props.batch.columns : ['task'])
const answerFields = computed(() => {
  const keys: string[] = []
  for (const item of items.value) {
    for (const key of Object.keys(item.output ?? {})) {
      if (!keys.includes(key)) keys.push(key)
    }
  }
  return keys
})
function cell(item: BatchRunItem, column: string): string {
  return column === 'task' && !props.batch.columns?.length ? item.task : (item.data?.[column] ?? '')
}
function answer(item: BatchRunItem, field: string): string {
  const value = item.output?.[field]
  return value === null || value === undefined ? '' : String(value)
}
const STATUS_LABEL: Record<string, string> = {
  pending: 'Waiting', running: 'Running', success: 'Done', error: 'Failed', timeout: 'Timed out', cancelled: 'Cancelled',
  skipped: 'Skipped'
}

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
            <span class="text-sm font-semibold tabular-nums">{{ batch.total_count }} row{{ batch.total_count === 1 ? '' : 's' }}</span>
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
            {{ batch.completed_count - (batch.empty_count ?? 0) }} answered<template v-if="batch.empty_count">
              · <span class="text-warning font-medium">{{ batch.empty_count }} nothing found</span>
            </template> · {{ batch.failed_count }} failed<template v-if="batch.skipped_count">
              · {{ batch.skipped_count }} skipped (empty)
            </template>
            <span v-if="batch.cancelled_count"> · {{ batch.cancelled_count }} cancelled</span>
            · {{ batch.concurrency }} at once<template v-if="batch.charged_credits">
              · {{ batch.charged_credits }} credit{{ batch.charged_credits === 1 ? '' : 's' }}
            </template>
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
        <span class="font-medium">Each row:</span> {{ batch.task_template }}
      </p>
    </div>

    <div class="rounded-xl border border-default bg-default overflow-hidden">
      <div class="flex items-center justify-between gap-3 px-4 py-2 border-b border-default">
        <span class="text-xs font-medium text-muted">Your table, with the agent's answers</span>
        <USelect
          v-model="filter"
          :items="filters"
          value-key="value"
          size="xs"
          class="w-36"
          aria-label="Show rows"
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
        No rows {{ filter === 'all' ? 'yet' : 'in this state' }}.
      </p>
      <div
        v-else
        class="overflow-x-auto"
      >
        <table
          class="w-full min-w-[36rem] text-xs"
          data-testid="batch-table"
        >
          <thead>
            <tr class="text-left text-muted">
              <th class="px-3 py-2 font-medium w-8">
                #
              </th>
              <th
                v-for="name in sourceColumns"
                :key="`c-${name}`"
                class="px-3 py-2 font-medium"
              >
                {{ name }}
              </th>
              <template v-if="answerFields.length">
                <th
                  v-for="name in answerFields"
                  :key="`a-${name}`"
                  class="px-3 py-2 font-medium bg-success/10 text-success"
                >
                  {{ name }}
                </th>
              </template>
              <th
                v-else
                class="px-3 py-2 font-medium bg-success/10 text-success"
              >
                answer
              </th>
              <th class="px-3 py-2 font-medium">
                <span class="sr-only">Status and run</span>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="item in items"
              :key="item.id"
              :data-status="item.empty ? 'empty' : item.status"
              class="border-t border-default align-top"
              :class="item.empty && 'bg-warning/5'"
            >
              <td class="px-3 py-2 text-muted tabular-nums">
                {{ item.position + 1 }}
              </td>
              <td
                v-for="name in sourceColumns"
                :key="name"
                class="px-3 py-2 max-w-64"
              >
                <span class="line-clamp-2 break-words">{{ cell(item, name) }}</span>
              </td>
              <template v-if="answerFields.length">
                <td
                  v-for="name in answerFields"
                  :key="name"
                  class="px-3 py-2 bg-success/5 max-w-56"
                  :class="item.status === 'error' || item.status === 'timeout' ? 'text-error' : ''"
                >
                  <span class="line-clamp-3 break-words">{{ item.status === 'success' ? answer(item, name) : (name === answerFields[0] ? item.error : '') }}</span>
                </td>
              </template>
              <td
                v-else
                class="px-3 py-2 bg-success/5 max-w-96"
                :class="!item.result && item.error ? 'text-error' : ''"
              >
                <span class="line-clamp-3 break-words">{{ item.result || item.error }}</span>
              </td>
              <td class="px-3 py-2 whitespace-nowrap text-right">
                <UBadge
                  :color="item.empty ? 'warning' : BATCH_ITEM_STATUS_COLORS[item.status]"
                  variant="subtle"
                  size="xs"
                >
                  {{ item.empty ? 'Nothing found' : STATUS_LABEL[item.status] ?? item.status }}
                </UBadge>
                <NuxtLink
                  v-if="item.run_id"
                  :to="`/runs/${item.run_id}`"
                  class="ml-2 text-primary hover:underline"
                >run</NuxtLink>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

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
