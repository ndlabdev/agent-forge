<script setup lang="ts">
import type { AdminUserOut, UserSortField } from '~/types/admin'
import { ADMIN_USER_COLUMNS, getTier } from '~/utils/constants'

const props = defineProps<{
  users: AdminUserOut[]
  loading: boolean
  sortBy: UserSortField
  sortOrder: 'asc' | 'desc'
  updatingUserId: string | null
  hasActiveFilters: boolean
  getDropdownItems: (user: AdminUserOut) => unknown[][]
}>()

const emit = defineEmits<{
  sort: [field: UserSortField]
  toggleActive: [user: AdminUserOut]
  clearFilters: []
  viewDetail: [user: AdminUserOut]
}>()

function getSortIcon(field: UserSortField) {
  if (props.sortBy !== field) return 'i-lucide-arrow-up-down'
  return props.sortOrder === 'asc' ? 'i-lucide-arrow-up' : 'i-lucide-arrow-down'
}

function isSortActive(field: UserSortField) {
  return props.sortBy === field
}
</script>

<template>
  <UTable
    :data="users"
    :columns="ADMIN_USER_COLUMNS"
    :loading="loading"
    sticky
    class="w-full"
  >
    <!-- Sortable headers -->
    <template #user-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'email')"
      >
        User
        <UIcon
          :name="getSortIcon('email')"
          class="size-3.5"
          :class="isSortActive('email') ? 'text-primary' : 'text-muted'"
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

    <template #activity-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'total_runs')"
      >
        Activity
        <UIcon
          :name="getSortIcon('total_runs')"
          class="size-3.5"
          :class="isSortActive('total_runs') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <template #joined-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'created_at')"
      >
        Joined
        <UIcon
          :name="getSortIcon('created_at')"
          class="size-3.5"
          :class="isSortActive('created_at') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <!-- User column -->
    <template #user-cell="{ row }">
      <div class="flex items-center gap-3 py-1">
        <div
          class="flex items-center justify-center size-8 rounded-full shrink-0 text-xs font-bold"
          :class="row.original.is_active
            ? 'bg-primary-100 dark:bg-primary-900/30 text-primary'
            : 'bg-red-100 dark:bg-red-900/30 text-red-500'"
        >
          {{ (row.original.name || row.original.email).charAt(0).toUpperCase() }}
        </div>
        <div class="min-w-0">
          <div class="flex items-center gap-1.5">
            <span class="text-sm font-medium truncate max-w-48">
              {{ row.original.name || '—' }}
            </span>
            <UBadge
              v-if="row.original.is_admin"
              color="warning"
              variant="subtle"
              size="xs"
            >
              Admin
            </UBadge>
            <UIcon
              v-if="row.original.is_verified"
              name="i-lucide-badge-check"
              class="size-4 text-blue-500 shrink-0"
            />
          </div>
          <div class="flex items-center gap-1.5 mt-0.5">
            <p class="text-xs text-muted truncate max-w-48">
              {{ row.original.email }}
            </p>
            <UBadge
              v-for="provider in (row.original.oauth_providers ?? [])"
              :key="provider"
              color="neutral"
              variant="subtle"
              size="xs"
            >
              {{ provider }}
            </UBadge>
          </div>
        </div>
      </div>
    </template>

    <!-- Tier column -->
    <template #tier-cell="{ row }">
      <UBadge
        :color="getTier(row.original.tier).color"
        variant="subtle"
        size="xs"
        class="capitalize"
      >
        {{ row.original.tier }}
      </UBadge>
    </template>

    <!-- Credits column -->
    <template #credits-cell="{ row }">
      <span class="text-sm tabular-nums font-medium">
        {{ formatNumber(row.original.credits) }}
      </span>
    </template>

    <!-- Activity column -->
    <template #activity-cell="{ row }">
      <div class="text-xs text-muted space-y-0.5">
        <p>
          <span class="font-medium text-foreground tabular-nums">{{ row.original.total_agents }}</span> agents
        </p>
        <p>
          <span class="font-medium text-foreground tabular-nums">{{ row.original.total_runs }}</span> runs
        </p>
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
          {{ row.original.is_active ? 'Active' : 'Banned' }}
        </span>
      </div>
    </template>

    <!-- Joined column -->
    <template #joined-cell="{ row }">
      <div class="text-xs text-muted">
        <p>{{ formatDateTimeShort(row.original.created_at) }}</p>
        <p
          v-if="row.original.last_login_at"
          class="mt-0.5"
        >
          Last: {{ formatTimeAgo(row.original.last_login_at) }}
        </p>
        <p
          v-else
          class="mt-0.5 italic"
        >
          Never logged in
        </p>
      </div>
    </template>

    <!-- Actions column -->
    <template #actions-cell="{ row }">
      <div class="flex items-center justify-end gap-1">
        <UButton
          icon="i-lucide-eye"
          variant="ghost"
          size="xs"
          @click="emit('viewDetail', row.original)"
        />
        <UTooltip :text="row.original.is_active ? 'Ban' : 'Unban'">
          <UButton
            :icon="row.original.is_active ? 'i-lucide-ban' : 'i-lucide-check-circle'"
            size="xs"
            variant="ghost"
            :color="row.original.is_active ? 'error' : 'success'"
            :loading="updatingUserId === row.original.id"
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
            name="i-lucide-users"
            class="size-6 text-muted"
          />
        </div>
        <p class="text-sm font-medium">
          No users found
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
