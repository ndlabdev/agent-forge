<script setup lang="ts">
import type { AdminRunOut, RunSortField } from '~/types/admin'
import { ADMIN_RUN_COLUMNS, STATUS_LABELS } from '~/utils/constants'
import type { BadgeColor } from '~/types/ui'

const { modelLabels } = useAIModelMaps()

const props = defineProps<{
  runs: AdminRunOut[]
  loading: boolean
  sortBy: RunSortField
  sortOrder: 'asc' | 'desc'
  hasActiveFilters: boolean
}>()

const emit = defineEmits<{
  sort: [field: RunSortField]
  viewDetail: [run: AdminRunOut]
  clearFilters: []
}>()

function getSortIcon(field: RunSortField) {
  if (props.sortBy !== field) return 'i-lucide-arrow-up-down'
  return props.sortOrder === 'asc' ? 'i-lucide-arrow-up' : 'i-lucide-arrow-down'
}

function isSortActive(field: RunSortField) {
  return props.sortBy === field
}

const STATUS_BADGE_COLORS: Record<string, BadgeColor> = {
  success: 'success',
  error: 'error',
  timeout: 'warning',
  running: 'info',
  pending: 'neutral'
}
</script>

<template>
  <UTable
    :data="runs"
    :columns="ADMIN_RUN_COLUMNS"
    :loading="loading"
    sticky
    class="w-full"
  >
    <!-- Sortable headers -->
    <template #task-header>
      Task
    </template>

    <template #agent-header>
      Agent
    </template>

    <template #model-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'model_used')"
      >
        Model
        <UIcon
          :name="getSortIcon('model_used')"
          class="size-3.5"
          :class="isSortActive('model_used') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <template #cost-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'credits_used')"
      >
        Cost
        <UIcon
          :name="getSortIcon('credits_used')"
          class="size-3.5"
          :class="isSortActive('credits_used') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <template #status-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'status')"
      >
        Status
        <UIcon
          :name="getSortIcon('status')"
          class="size-3.5"
          :class="isSortActive('status') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <template #created-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'created_at')"
      >
        Created
        <UIcon
          :name="getSortIcon('created_at')"
          class="size-3.5"
          :class="isSortActive('created_at') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <!-- Task column -->
    <template #task-cell="{ row }">
      <div class="min-w-0 max-w-64">
        <p class="text-sm truncate">
          {{ row.original.task || 'No task' }}
        </p>
        <p class="text-xs text-muted truncate mt-0.5">
          {{ row.original.owner_email }}
        </p>
      </div>
    </template>

    <!-- Agent column -->
    <template #agent-cell="{ row }">
      <span class="text-sm truncate max-w-32 block">
        {{ row.original.agent_name || '—' }}
      </span>
    </template>

    <!-- Model column -->
    <template #model-cell="{ row }">
      <UBadge
        v-if="row.original.model_used"
        color="neutral"
        variant="subtle"
        size="xs"
      >
        {{ modelLabels[row.original.model_used] || row.original.model_used }}
      </UBadge>
      <span
        v-else
        class="text-xs text-muted"
      >—</span>
    </template>

    <!-- Cost column -->
    <template #cost-cell="{ row }">
      <div class="text-xs text-muted space-y-0.5">
        <p>
          <span class="font-medium text-foreground tabular-nums">{{ row.original.credits_used }}</span> credits
        </p>
        <p>
          <span class="tabular-nums">{{ formatDuration(row.original.duration_ms) }}</span>
        </p>
      </div>
    </template>

    <!-- Status column -->
    <template #status-cell="{ row }">
      <UBadge
        :color="STATUS_BADGE_COLORS[row.original.status] || 'neutral'"
        variant="subtle"
        size="xs"
      >
        {{ STATUS_LABELS[row.original.status] || row.original.status }}
      </UBadge>
    </template>

    <!-- Created column -->
    <template #created-cell="{ row }">
      <span class="text-xs text-muted">
        {{ formatDateTimeShort(row.original.created_at) }}
      </span>
    </template>

    <!-- Actions column -->
    <template #actions-cell="{ row }">
      <div class="flex items-center justify-end">
        <UTooltip text="View details">
          <UButton
            icon="i-lucide-eye"
            size="xs"
            variant="ghost"
            color="neutral"
            @click="emit('viewDetail', row.original)"
          />
        </UTooltip>
      </div>
    </template>

    <!-- Empty state -->
    <template #empty>
      <div class="flex flex-col items-center justify-center py-12">
        <div class="flex items-center justify-center size-12 rounded-xl bg-muted/50 mb-3">
          <UIcon
            name="i-lucide-play-circle"
            class="size-6 text-muted"
          />
        </div>
        <p class="text-sm font-medium">
          No runs found
        </p>
        <p class="text-xs text-muted mt-1">
          Try adjusting your search or filters
        </p>
        <UButton
          v-if="hasActiveFilters"
          label="Clear all filters"
          variant="ghost"
          color="primary"
          size="sm"
          class="mt-3"
          @click="emit('clearFilters')"
        />
      </div>
    </template>
  </UTable>
</template>
