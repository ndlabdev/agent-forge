<script setup lang="ts">
import type { AdminAgentOut, AgentSortField } from '~/types/admin'
import { ADMIN_AGENT_COLUMNS } from '~/utils/constants'

const { modelLabels } = useAIModelMaps()

const props = defineProps<{
  agents: AdminAgentOut[]
  loading: boolean
  sortBy: AgentSortField
  sortOrder: 'asc' | 'desc'
  updatingAgentId: string | null
  hasActiveFilters: boolean
  getDropdownItems: (agent: AdminAgentOut) => unknown[][]
}>()

const emit = defineEmits<{
  sort: [field: AgentSortField]
  toggleActive: [agent: AdminAgentOut]
  viewDetail: [agent: AdminAgentOut]
  clearFilters: []
}>()

function getSortIcon(field: AgentSortField) {
  if (props.sortBy !== field) return 'i-lucide-arrow-up-down'
  return props.sortOrder === 'asc' ? 'i-lucide-arrow-up' : 'i-lucide-arrow-down'
}

function toggleLabel(a: AdminAgentOut) {
  return a.is_active ? 'Deactivate' : a.deleted ? 'Restore' : 'Activate'
}

function isSortActive(field: AgentSortField) {
  return props.sortBy === field
}
</script>

<template>
  <UTable
    :data="agents"
    :columns="ADMIN_AGENT_COLUMNS"
    :loading="loading"
    sticky
    class="w-full"
  >
    <!-- Sortable headers -->
    <template #agent-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'name')"
      >
        Agent
        <UIcon
          :name="getSortIcon('name')"
          class="size-3.5"
          :class="isSortActive('name') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <template #model-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'model_preference')"
      >
        Model
        <UIcon
          :name="getSortIcon('model_preference')"
          class="size-3.5"
          :class="isSortActive('model_preference') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <template #stats-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'total_runs')"
      >
        Stats
        <UIcon
          :name="getSortIcon('total_runs')"
          class="size-3.5"
          :class="isSortActive('total_runs') ? 'text-primary' : 'text-muted'"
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

    <!-- Agent column -->
    <template #agent-cell="{ row }">
      <div class="flex items-center gap-3 py-1">
        <div
          class="flex items-center justify-center size-8 rounded-lg shrink-0"
          :class="row.original.is_active
            ? 'bg-primary-100 dark:bg-primary-900/30 text-primary'
            : 'bg-red-100 dark:bg-red-900/30 text-red-500'"
        >
          <UIcon
            name="i-lucide-bot"
            class="size-4"
          />
        </div>
        <div class="min-w-0">
          <div class="flex items-center gap-1.5">
            <span class="text-sm font-medium truncate max-w-48">
              {{ row.original.name }}
            </span>
            <UBadge
              v-if="row.original.is_public"
              color="info"
              variant="subtle"
              size="xs"
            >
              Public
            </UBadge>
          </div>
          <p class="text-xs text-muted truncate max-w-48 mt-0.5">
            {{ row.original.owner_email }}
          </p>
        </div>
      </div>
    </template>

    <!-- Model column -->
    <template #model-cell="{ row }">
      <UBadge
        color="neutral"
        variant="subtle"
        size="xs"
      >
        {{ modelLabels[row.original.model_preference] || row.original.model_preference }}
      </UBadge>
    </template>

    <!-- Stats column -->
    <template #stats-cell="{ row }">
      <div class="text-xs text-muted space-y-0.5">
        <p>
          <span class="font-medium text-foreground tabular-nums">{{ formatNumber(row.original.total_runs) }}</span> runs
        </p>
        <p>
          <span class="font-medium text-foreground tabular-nums">{{ row.original.clone_count }}</span> clones
        </p>
      </div>
    </template>

    <!-- Status column -->
    <template #status-cell="{ row }">
      <div class="flex items-center gap-1.5">
        <span
          class="size-2 rounded-full shrink-0"
          :class="row.original.is_active ? 'bg-green-500' : row.original.deleted ? 'bg-neutral-400' : 'bg-red-500'"
        />
        <span
          class="text-xs font-medium"
          :class="row.original.is_active
            ? 'text-green-700 dark:text-green-300'
            : row.original.deleted ? 'text-toned' : 'text-red-700 dark:text-red-300'"
        >
          {{ row.original.is_active ? 'Active'
            : row.original.deleted === 'in_trash' ? 'Deleted by owner'
              : row.original.deleted === 'for_good' ? 'Deleted for good' : 'Disabled' }}
        </span>
      </div>
    </template>

    <!-- Created column -->
    <template #created-cell="{ row }">
      <span class="text-xs text-muted">
        {{ formatDateTimeShort(row.original.created_at) }}
      </span>
    </template>

    <!-- Actions column -->
    <template #actions-cell="{ row }">
      <div class="flex items-center justify-end gap-1">
        <UTooltip text="View details">
          <UButton
            icon="i-lucide-eye"
            size="xs"
            variant="ghost"
            color="neutral"
            :aria-label="`View details of ${row.original.name}`"
            @click="emit('viewDetail', row.original)"
          />
        </UTooltip>

        <UTooltip
          v-if="row.original.deleted !== 'for_good'"
          :text="toggleLabel(row.original)"
        >
          <UButton
            :icon="row.original.is_active ? 'i-lucide-power-off' : row.original.deleted ? 'i-lucide-undo-2' : 'i-lucide-power'"
            size="xs"
            variant="ghost"
            :color="row.original.is_active ? 'error' : 'success'"
            :loading="updatingAgentId === row.original.id"
            :aria-label="`${toggleLabel(row.original)} ${row.original.name}`"
            @click="emit('toggleActive', row.original)"
          />
        </UTooltip>

        <UDropdownMenu :items="getDropdownItems(row.original)">
          <UButton
            icon="i-lucide-more-vertical"
            size="xs"
            variant="ghost"
            color="neutral"
            :aria-label="`More for ${row.original.name}`"
          />
        </UDropdownMenu>
      </div>
    </template>

    <!-- Empty state -->
    <template #empty>
      <div class="flex flex-col items-center justify-center py-12">
        <div class="flex items-center justify-center size-12 rounded-xl bg-muted/50 mb-3">
          <UIcon
            name="i-lucide-bot"
            class="size-6 text-muted"
          />
        </div>
        <p class="text-sm font-medium">
          No agents found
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
