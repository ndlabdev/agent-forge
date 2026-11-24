<script setup lang="ts">
import type { BatchRun } from '~/types/batch-run'
import { formatShortDate } from '~/utils/formatters'
import { BATCH_STATUS_COLORS } from '~/utils/constants'

defineProps<{
  batches: BatchRun[]
}>()

defineEmits<{
  select: [batchId: string]
}>()
</script>

<template>
  <div
    v-if="batches.length"
    class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden"
  >
    <button
      v-for="batch in batches"
      :key="batch.id"
      class="w-full flex items-center justify-between gap-4 px-4 py-3 hover:bg-muted/30 transition-colors text-left"
      @click="$emit('select', batch.id)"
    >
      <div class="min-w-0">
        <div class="flex items-center gap-2">
          <span class="text-xs font-semibold tabular-nums">{{ batch.total_count }} row{{ batch.total_count === 1 ? '' : 's' }}</span>
          <UBadge
            :color="BATCH_STATUS_COLORS[batch.status]"
            variant="subtle"
            size="xs"
          >
            {{ batch.status }}
          </UBadge>
        </div>
        <p class="text-xs text-muted mt-0.5">
          {{ batch.completed_count }} done, {{ batch.failed_count }} failed
          &middot; {{ formatShortDate(batch.created_at) }}
        </p>
      </div>
      <UIcon
        name="i-lucide-chevron-right"
        class="size-4 text-muted shrink-0"
      />
    </button>
  </div>
</template>
