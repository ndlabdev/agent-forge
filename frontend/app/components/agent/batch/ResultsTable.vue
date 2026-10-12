<script setup lang="ts">
import type { BatchRunDetail } from '~/types/batch-run'
import { formatShortDate } from '~/utils/formatters'
import { BATCH_STOP_REASONS, BATCH_STATUS_COLORS, BATCH_ITEM_STATUS_COLORS } from '~/utils/constants'

defineProps<{
  batch: BatchRunDetail
}>()

defineEmits<{
  cancel: []
  export: []
}>()

const columns = [
  { accessorKey: 'position', header: '#' },
  { accessorKey: 'task', header: 'Task' },
  { accessorKey: 'status', header: 'Status' },
  { accessorKey: 'result', header: 'Result' }
]
</script>

<template>
  <div class="space-y-4">
    <!-- Summary card -->
    <div class="rounded-xl border border-default bg-default p-4">
      <div class="flex items-center justify-between gap-4">
        <div class="flex items-center gap-3">
          <div class="flex items-center justify-center size-10 rounded-xl bg-amber-100 dark:bg-amber-900/30">
            <UIcon
              name="i-lucide-layers"
              class="size-5 text-amber-600 dark:text-amber-400"
            />
          </div>
          <div>
            <div class="flex items-center gap-2">
              <p class="text-sm font-semibold">
                Batch Run
              </p>
              <UBadge
                :color="BATCH_STATUS_COLORS[batch.status]"
                variant="subtle"
                size="xs"
              >
                {{ batch.status }}
              </UBadge>
            </div>
            <p class="text-xs text-muted mt-0.5">
              {{ batch.completed_count + batch.failed_count }}/{{ batch.total_count }} completed
              <span v-if="batch.failed_count"> &middot; {{ batch.failed_count }} failed</span>
              <span v-if="batch.cancelled_count"> &middot; {{ batch.cancelled_count }} cancelled</span>
              &middot; {{ formatShortDate(batch.created_at) }}
            </p>
          </div>
        </div>

        <div class="flex items-center gap-1.5">
          <UButton
            v-if="batch.status === 'running' || batch.status === 'pending'"
            label="Cancel"
            icon="i-lucide-square"
            size="xs"
            color="error"
            variant="ghost"
            @click="$emit('cancel')"
          />
          <UButton
            label="Export"
            icon="i-lucide-download"
            size="xs"
            variant="ghost"
            color="neutral"
            @click="$emit('export')"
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

      <!-- Progress bar -->
      <div
        v-if="batch.status === 'running'"
        class="mt-3 h-1.5 rounded-full bg-muted/30 overflow-hidden"
      >
        <div
          class="h-full bg-primary rounded-full transition-all duration-500"
          :style="{ width: `${((batch.completed_count + batch.failed_count) / batch.total_count) * 100}%` }"
        />
      </div>
    </div>

    <!-- Items table -->
    <div class="rounded-xl border border-default bg-default overflow-hidden">
      <UTable
        :data="batch.items"
        :columns="columns"
        class="w-full"
      >
        <template #position-cell="{ row }">
          <span class="text-xs text-muted tabular-nums">{{ row.original.position + 1 }}</span>
        </template>

        <template #task-cell="{ row }">
          <span class="text-xs truncate max-w-50 block">{{ row.original.task }}</span>
        </template>

        <template #status-cell="{ row }">
          <UBadge
            :color="BATCH_ITEM_STATUS_COLORS[row.original.status]"
            variant="subtle"
            size="xs"
          >
            {{ row.original.status }}
          </UBadge>
        </template>

        <template #result-cell="{ row }">
          <span class="text-xs text-muted truncate max-w-75 block">
            {{ row.original.error || row.original.result || '—' }}
          </span>
        </template>

        <template #empty>
          <div class="flex flex-col items-center justify-center py-8">
            <UIcon
              name="i-lucide-inbox"
              class="size-6 text-muted mb-2"
            />
            <p class="text-xs text-muted">
              No items yet
            </p>
          </div>
        </template>
      </UTable>
    </div>
  </div>
</template>
