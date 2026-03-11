<script setup lang="ts">
import type { AdminOrgOut, OrgSortField } from '~/types/admin'
import { ADMIN_ORG_COLUMNS } from '~/utils/constants'

const props = defineProps<{
  orgs: AdminOrgOut[]
  loading: boolean
  sortBy: OrgSortField
  sortOrder: 'asc' | 'desc'
  updatingOrgId: string | null
  hasActiveFilters: boolean
  getDropdownItems: (org: AdminOrgOut) => unknown[][]
}>()

const emit = defineEmits<{
  sort: [field: OrgSortField]
  toggleActive: [org: AdminOrgOut]
  viewDetail: [org: AdminOrgOut]
  clearFilters: []
}>()

function getSortIcon(field: OrgSortField) {
  if (props.sortBy !== field) return 'i-lucide-arrow-up-down'
  return props.sortOrder === 'asc' ? 'i-lucide-arrow-up' : 'i-lucide-arrow-down'
}

function isSortActive(field: OrgSortField) {
  return props.sortBy === field
}

const TIER_COLORS: Record<string, string> = {
  free: 'neutral',
  pro: 'primary',
  business: 'info'
}
</script>

<template>
  <UTable
    :data="orgs"
    :columns="ADMIN_ORG_COLUMNS"
    :loading="loading"
    sticky
    class="w-full"
  >
    <!-- Sortable headers -->
    <template #org-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'name')"
      >
        Organization
        <UIcon
          :name="getSortIcon('name')"
          class="size-3.5"
          :class="isSortActive('name') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <template #tier-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'tier')"
      >
        Tier
        <UIcon
          :name="getSortIcon('tier')"
          class="size-3.5"
          :class="isSortActive('tier') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <template #credits-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'credits')"
      >
        Credits
        <UIcon
          :name="getSortIcon('credits')"
          class="size-3.5"
          :class="isSortActive('credits') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <template #members-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'member_count')"
      >
        Members
        <UIcon
          :name="getSortIcon('member_count')"
          class="size-3.5"
          :class="isSortActive('member_count') ? 'text-primary' : 'text-muted'"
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

    <!-- Org column -->
    <template #org-cell="{ row }">
      <div class="flex items-center gap-3 py-1">
        <div
          class="flex items-center justify-center size-8 rounded-lg shrink-0"
          :class="row.original.is_active
            ? 'bg-primary-100 dark:bg-primary-900/30 text-primary'
            : 'bg-red-100 dark:bg-red-900/30 text-red-500'"
        >
          <UIcon
            name="i-lucide-building-2"
            class="size-4"
          />
        </div>
        <div class="min-w-0">
          <span class="text-sm font-medium truncate max-w-48 block">
            {{ row.original.name }}
          </span>
          <div class="flex items-center gap-1.5 mt-0.5">
            <span class="text-xs text-muted font-mono truncate max-w-32">
              {{ row.original.slug }}
            </span>
            <span
              v-if="row.original.owner_email"
              class="text-xs text-muted"
            >
              &middot; {{ row.original.owner_email }}
            </span>
          </div>
        </div>
      </div>
    </template>

    <!-- Tier column -->
    <template #tier-cell="{ row }">
      <UBadge
        :color="(TIER_COLORS[row.original.tier] as any) || 'neutral'"
        variant="subtle"
        size="xs"
        class="capitalize"
      >
        {{ row.original.tier }}
      </UBadge>
    </template>

    <!-- Credits column -->
    <template #credits-cell="{ row }">
      <span class="text-sm font-medium tabular-nums">
        {{ formatNumber(row.original.credits) }}
      </span>
    </template>

    <!-- Members column -->
    <template #members-cell="{ row }">
      <span class="text-sm tabular-nums">
        {{ row.original.member_count }}
      </span>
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
            @click="emit('viewDetail', row.original)"
          />
        </UTooltip>

        <UTooltip :text="row.original.is_active ? 'Deactivate' : 'Activate'">
          <UButton
            :icon="row.original.is_active ? 'i-lucide-power-off' : 'i-lucide-power'"
            size="xs"
            variant="ghost"
            :color="row.original.is_active ? 'error' : 'success'"
            :loading="updatingOrgId === row.original.id"
            @click="emit('toggleActive', row.original)"
          />
        </UTooltip>

        <UDropdownMenu :items="getDropdownItems(row.original)">
          <UButton
            icon="i-lucide-more-vertical"
            size="xs"
            variant="ghost"
            color="neutral"
          />
        </UDropdownMenu>
      </div>
    </template>

    <!-- Empty state -->
    <template #empty>
      <div class="flex flex-col items-center justify-center py-12">
        <div class="flex items-center justify-center size-12 rounded-xl bg-muted/50 mb-3">
          <UIcon
            name="i-lucide-building-2"
            class="size-6 text-muted"
          />
        </div>
        <p class="text-sm font-medium">
          No organizations found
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
