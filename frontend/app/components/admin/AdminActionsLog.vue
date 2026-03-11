<script setup lang="ts">
import type { AdminAuditLogOut } from '~/types/admin'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

const ADMIN_ACTIONS: Record<string, { label: string, icon: string, color: string }> = {
  update_user: { label: 'Update User', icon: 'i-lucide-user-cog', color: 'text-blue-500' },
  moderate_agent: { label: 'Moderate Agent', icon: 'i-lucide-bot', color: 'text-violet-500' },
  update_org: { label: 'Update Organization', icon: 'i-lucide-building-2', color: 'text-cyan-500' },
  adjust_credits: { label: 'Adjust Credits', icon: 'i-lucide-coins', color: 'text-amber-500' }
}

const ADMIN_ACTION_OPTIONS = Object.entries(ADMIN_ACTIONS).map(([value, { label }]) => ({ label, value }))

const TARGET_TYPE_OPTIONS = [
  { label: 'User', value: 'user' },
  { label: 'Agent', value: 'agent' },
  { label: 'Organization', value: 'org' }
]

function getAdminActionInfo(action: string) {
  return ADMIN_ACTIONS[action] ?? { label: action, icon: 'i-lucide-shield', color: 'text-muted' }
}

const filterAction = ref<string | undefined>()
const filterTargetType = ref<string | undefined>()

const hasActiveFilters = computed(() => filterAction.value !== undefined || filterTargetType.value !== undefined)

function clearFilters() {
  filterAction.value = undefined
  filterTargetType.value = undefined
}

const { api } = useApi()

const queryParams = computed(() => ({
  ...(filterAction.value ? { action: filterAction.value } : {}),
  ...(filterTargetType.value ? { target_type: filterTargetType.value } : {})
}))

const {
  data,
  isLoading,
  hasNextPage,
  isFetchingNextPage,
  fetchNextPage
} = useInfiniteQuery({
  queryKey: computed(() => queryKeys.admin.adminActions(queryParams.value)),
  queryFn: ({ pageParam }) =>
    api<ApiResponse<AdminAuditLogOut[]> & { meta: { next_cursor: string | null, total: number } }>('/admin/audit-logs/admin-actions', {
      params: { ...queryParams.value, ...(pageParam ? { cursor: pageParam } : {}), limit: 20 }
    }),
  initialPageParam: undefined as string | undefined,
  getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
  staleTime: 30_000
})

const actions = computed(() => data.value?.pages.flatMap(p => p.data) ?? [])
const total = computed(() => data.value?.pages[0]?.meta?.total ?? 0)

function formatChanges(changes: string | null): string {
  if (!changes) return ''
  try {
    const parsed = JSON.parse(changes)
    return Object.entries(parsed)
      .map(([key, value]) => `${key}: ${value}`)
      .join(', ')
  } catch {
    return changes
  }
}
</script>

<template>
  <section class="space-y-3">
    <div class="flex items-center justify-between px-1">
      <div>
        <h2 class="text-sm font-semibold">
          Admin Actions
        </h2>
        <p class="text-xs text-muted mt-0.5">
          User moderation, credit adjustments and other administrative actions
        </p>
      </div>
      <UBadge
        v-if="total > 0"
        color="neutral"
        variant="subtle"
        size="xs"
      >
        {{ total }} total
      </UBadge>
    </div>

    <div class="rounded-xl border border-default bg-default overflow-hidden">
      <!-- Filters -->
      <div class="flex items-center gap-3 flex-wrap p-3 border-b border-default">
        <USelect
          :model-value="filterAction"
          :items="ADMIN_ACTION_OPTIONS"
          value-key="value"
          placeholder="All Actions"
          class="w-48"
          @update:model-value="filterAction = $event || undefined"
        />
        <USelect
          :model-value="filterTargetType"
          :items="TARGET_TYPE_OPTIONS"
          value-key="value"
          placeholder="All Targets"
          class="w-40"
          @update:model-value="filterTargetType = $event || undefined"
        />
        <UButton
          v-if="hasActiveFilters"
          icon="i-lucide-x"
          label="Clear"
          variant="ghost"
          color="neutral"
          size="xs"
          @click="clearFilters"
        />
      </div>

      <!-- Loading -->
      <div
        v-if="isLoading"
        class="divide-y divide-default"
      >
        <div
          v-for="i in 5"
          :key="i"
          class="flex items-center gap-3 px-4 py-3"
        >
          <USkeleton class="size-8 rounded-lg" />
          <div class="flex-1 space-y-1.5">
            <USkeleton class="h-3.5 w-56" />
            <USkeleton class="h-3 w-72" />
          </div>
        </div>
      </div>

      <!-- Actions List -->
      <div
        v-else-if="actions.length"
        class="divide-y divide-default"
      >
        <div
          v-for="entry in actions"
          :key="entry.id"
          class="flex items-start gap-3 px-4 py-3 hover:bg-muted/30 transition-colors"
        >
          <div
            class="flex items-center justify-center size-8 rounded-lg shrink-0 mt-0.5"
            :class="getAdminActionInfo(entry.action).color.includes('blue')
              ? 'bg-blue-100 dark:bg-blue-900/30'
              : getAdminActionInfo(entry.action).color.includes('violet')
                ? 'bg-violet-100 dark:bg-violet-900/30'
                : getAdminActionInfo(entry.action).color.includes('cyan')
                  ? 'bg-cyan-100 dark:bg-cyan-900/30'
                  : getAdminActionInfo(entry.action).color.includes('amber')
                    ? 'bg-amber-100 dark:bg-amber-900/30'
                    : 'bg-muted/50'"
          >
            <UIcon
              :name="getAdminActionInfo(entry.action).icon"
              class="size-4"
              :class="getAdminActionInfo(entry.action).color"
            />
          </div>
          <div class="flex-1 min-w-0">
            <div class="flex items-center gap-2 flex-wrap">
              <span class="text-xs font-medium">
                {{ getAdminActionInfo(entry.action).label }}
              </span>
              <UBadge
                color="neutral"
                variant="subtle"
                size="xs"
              >
                {{ entry.target_type }}
              </UBadge>
              <span class="text-[10px] font-mono text-muted">
                {{ entry.target_id.slice(0, 8) }}...
              </span>
            </div>
            <div class="flex items-center gap-1.5 mt-0.5 text-[11px] text-muted flex-wrap">
              <UIcon
                name="i-lucide-shield"
                class="size-3 shrink-0"
              />
              <span>{{ entry.admin_email }}</span>
              <span class="text-muted/40">&middot;</span>
              <span>{{ formatDateTimeShort(entry.created_at) }}</span>
              <template v-if="entry.ip_address">
                <span class="text-muted/40">&middot;</span>
                <span class="font-mono">{{ entry.ip_address }}</span>
              </template>
            </div>
            <!-- Changes detail -->
            <p
              v-if="formatChanges(entry.changes)"
              class="mt-1 text-[11px] text-muted bg-muted/30 rounded-md px-2 py-1 font-mono truncate max-w-lg"
            >
              {{ formatChanges(entry.changes) }}
            </p>
          </div>
        </div>
      </div>

      <!-- Empty State -->
      <div
        v-else
        class="flex flex-col items-center justify-center py-14 text-center"
      >
        <div class="flex items-center justify-center size-10 rounded-xl bg-muted/60 mb-3">
          <UIcon
            name="i-lucide-shield"
            class="size-5 text-muted"
          />
        </div>
        <p class="text-sm font-medium mb-0.5">
          {{ hasActiveFilters ? 'No matching actions' : 'No admin actions yet' }}
        </p>
        <p class="text-xs text-muted">
          {{ hasActiveFilters ? 'Try adjusting your filters' : 'Admin actions will appear here' }}
        </p>
      </div>

      <!-- Load More -->
      <div
        v-if="hasNextPage"
        class="flex justify-center px-4 py-3 border-t border-default"
      >
        <UButton
          label="Load more"
          icon="i-lucide-chevrons-down"
          variant="ghost"
          color="neutral"
          size="xs"
          :loading="isFetchingNextPage"
          @click="fetchNextPage()"
        />
      </div>
    </div>
  </section>
</template>
