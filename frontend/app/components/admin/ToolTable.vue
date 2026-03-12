<script setup lang="ts">
import type { AdminToolOut, ToolSortField } from '~/types/admin'
import { TOOL_CATEGORY_LABELS, TOOL_CATEGORY_ICONS, TOOL_CATEGORY_COLORS } from '~/utils/constants'

const props = defineProps<{
  tools: AdminToolOut[]
  loading: boolean
  sortBy: ToolSortField
  sortOrder: 'asc' | 'desc'
  togglingToolId: string | null
  hasActiveFilters: boolean
}>()

const emit = defineEmits<{
  sort: [field: ToolSortField]
  toggleActive: [tool: AdminToolOut]
  viewDetail: [tool: AdminToolOut]
  clearFilters: []
}>()

const columns = [
  { accessorKey: 'tool', header: 'Tool' },
  { accessorKey: 'category', header: 'Category' },
  { accessorKey: 'status', header: 'Status' },
  { accessorKey: 'order', header: 'Order' },
  { accessorKey: 'updated', header: 'Updated' },
  { accessorKey: 'actions', header: '' }
]

function getSortIcon(field: ToolSortField) {
  if (props.sortBy !== field) return 'i-lucide-arrow-up-down'
  return props.sortOrder === 'asc' ? 'i-lucide-arrow-up' : 'i-lucide-arrow-down'
}

function isSortActive(field: ToolSortField) {
  return props.sortBy === field
}
</script>

<template>
  <UTable
    :data="tools"
    :columns="columns"
    :loading="loading"
    sticky
    class="w-full"
  >
    <!-- Sortable headers -->
    <template #tool-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'name')"
      >
        Tool
        <UIcon
          :name="getSortIcon('name')"
          class="size-3.5"
          :class="isSortActive('name') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <template #category-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'category')"
      >
        Category
        <UIcon
          :name="getSortIcon('category')"
          class="size-3.5"
          :class="isSortActive('category') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <template #order-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'sort_order')"
      >
        Order
        <UIcon
          :name="getSortIcon('sort_order')"
          class="size-3.5"
          :class="isSortActive('sort_order') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <template #updated-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'created_at')"
      >
        Updated
        <UIcon
          :name="getSortIcon('created_at')"
          class="size-3.5"
          :class="isSortActive('created_at') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <!-- Tool column -->
    <template #tool-cell="{ row }">
      <div class="flex items-center gap-3 py-1">
        <div
          class="flex items-center justify-center size-8 rounded-lg shrink-0"
          :class="row.original.is_active
            ? 'bg-primary-100 dark:bg-primary-900/30 text-primary'
            : 'bg-muted/50 text-muted'"
        >
          <UIcon
            :name="TOOL_CATEGORY_ICONS[row.original.category] || 'i-lucide-wrench'"
            class="size-4"
          />
        </div>
        <div class="min-w-0">
          <span class="text-sm font-medium truncate max-w-56 block">
            {{ row.original.display_name }}
          </span>
          <p class="text-xs text-muted truncate max-w-56 mt-0.5">
            {{ row.original.name }}
          </p>
        </div>
      </div>
    </template>

    <!-- Category column -->
    <template #category-cell="{ row }">
      <div class="flex items-center gap-1.5">
        <UIcon
          :name="TOOL_CATEGORY_ICONS[row.original.category] || 'i-lucide-folder'"
          class="size-3.5"
          :class="TOOL_CATEGORY_COLORS[row.original.category] || 'text-muted'"
        />
        <span class="text-xs">
          {{ TOOL_CATEGORY_LABELS[row.original.category] || row.original.category }}
        </span>
      </div>
    </template>

    <!-- Status column -->
    <template #status-cell="{ row }">
      <div class="flex items-center gap-1.5">
        <span
          class="size-2 rounded-full shrink-0"
          :class="row.original.is_active ? 'bg-green-500' : 'bg-red-500'"
        />
        <span
          class="text-xs font-medium"
          :class="row.original.is_active ? 'text-green-600 dark:text-green-400' : 'text-red-500 dark:text-red-400'"
        >
          {{ row.original.is_active ? 'Active' : 'Inactive' }}
        </span>
      </div>
    </template>

    <!-- Order column -->
    <template #order-cell="{ row }">
      <span class="text-xs text-muted tabular-nums">
        {{ row.original.sort_order }}
      </span>
    </template>

    <!-- Updated column -->
    <template #updated-cell="{ row }">
      <span class="text-xs text-muted">
        {{ formatDateTimeShort(row.original.updated_at) }}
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
            @click="emit('viewDetail', row.original)"
          />
        </UTooltip>

        <UTooltip :text="row.original.is_active ? 'Deactivate' : 'Activate'">
          <UButton
            :icon="row.original.is_active ? 'i-lucide-power-off' : 'i-lucide-power'"
            size="xs"
            variant="ghost"
            :color="row.original.is_active ? 'error' : 'success'"
            :loading="togglingToolId === row.original.id"
            @click="emit('toggleActive', row.original)"
          />
        </UTooltip>
      </div>
    </template>

    <!-- Empty state -->
    <template #empty>
      <div class="flex flex-col items-center justify-center py-12">
        <div class="flex items-center justify-center size-12 rounded-xl bg-muted/50 mb-3">
          <UIcon
            name="i-lucide-wrench"
            class="size-6 text-muted"
          />
        </div>
        <p class="text-sm font-medium">
          No tools found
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
