<script setup lang="ts">
import type { AdminUserEventOut } from '~/types/admin'
import type { ApiResponse } from '~/types/api'
import { getAuditActionInfo, AUDIT_ACTION_LABELS } from '~/utils/constants'
import { queryKeys } from '~/queries/keys'

const USER_ACTION_OPTIONS = Object.entries(AUDIT_ACTION_LABELS).map(([value, { label }]) => ({ label, value }))

const filterEmail = ref('')
const debouncedEmail = refDebounced(filterEmail, 400)
const filterAction = ref<string | undefined>()

const hasActiveFilters = computed(() => !!filterEmail.value || filterAction.value !== undefined)

function clearFilters() {
  filterEmail.value = ''
  filterAction.value = undefined
}

const { api } = useApi()

const queryParams = computed(() => ({
  ...(debouncedEmail.value ? { search: debouncedEmail.value } : {}),
  ...(filterAction.value ? { action: filterAction.value } : {})
}))

const {
  data,
  isLoading,
  hasNextPage,
  isFetchingNextPage,
  fetchNextPage
} = useInfiniteQuery({
  queryKey: computed(() => queryKeys.admin.userEvents(queryParams.value)),
  queryFn: ({ pageParam }) =>
    api<ApiResponse<AdminUserEventOut[]> & { meta: { next_cursor: string | null, total: number } }>('/admin/audit-logs/user-events', {
      params: { ...queryParams.value, ...(pageParam ? { cursor: pageParam } : {}), limit: 20 }
    }),
  initialPageParam: undefined as string | undefined,
  getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
  staleTime: 30_000
})

const events = computed(() => data.value?.pages.flatMap(p => p.data) ?? [])
const total = computed(() => data.value?.pages[0]?.meta?.total ?? 0)
</script>

<template>
  <section class="space-y-3">
    <div class="flex items-center justify-between px-1">
      <div>
        <h2 class="text-sm font-semibold">
          User Events
        </h2>
        <p class="text-xs text-muted mt-0.5">
          Login, registration, password changes and other user security events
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
        <UInput
          v-model="filterEmail"
          icon="i-lucide-search"
          placeholder="Search by email..."
          class="flex-1 min-w-48"
        />
        <USelect
          :model-value="filterAction"
          :items="USER_ACTION_OPTIONS"
          value-key="value"
          placeholder="All Actions"
          class="w-48"
          @update:model-value="filterAction = $event || undefined"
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
            <USkeleton class="h-3.5 w-48" />
            <USkeleton class="h-3 w-64" />
          </div>
        </div>
      </div>

      <!-- Events List -->
      <div
        v-else-if="events.length"
        class="divide-y divide-default"
      >
        <div
          v-for="entry in events"
          :key="entry.id"
          class="flex items-center gap-3 px-4 py-3 hover:bg-muted/30 transition-colors"
        >
          <div
            class="flex items-center justify-center size-8 rounded-lg shrink-0"
            :class="getAuditActionInfo(entry.action).color.includes('emerald')
              ? 'bg-emerald-100 dark:bg-emerald-900/30'
              : getAuditActionInfo(entry.action).color.includes('blue')
                ? 'bg-blue-100 dark:bg-blue-900/30'
                : getAuditActionInfo(entry.action).color.includes('amber')
                  ? 'bg-amber-100 dark:bg-amber-900/30'
                  : getAuditActionInfo(entry.action).color.includes('red')
                    ? 'bg-red-100 dark:bg-red-900/30'
                    : 'bg-muted/50'"
          >
            <UIcon
              :name="getAuditActionInfo(entry.action).icon"
              class="size-4"
              :class="getAuditActionInfo(entry.action).color"
            />
          </div>
          <div class="flex-1 min-w-0">
            <div class="flex items-center gap-2 flex-wrap">
              <span class="text-xs font-medium">
                {{ getAuditActionInfo(entry.action).label }}
              </span>
              <span class="text-xs text-muted truncate max-w-48">
                {{ entry.user_email }}
              </span>
            </div>
            <div class="flex items-center gap-1.5 mt-0.5 text-[11px] text-muted flex-wrap">
              <UIcon
                name="i-lucide-clock"
                class="size-3 shrink-0"
              />
              <span>{{ formatDateTimeShort(entry.created_at) }}</span>
              <template v-if="entry.ip_address">
                <span class="text-muted/40">&middot;</span>
                <span class="font-mono">{{ entry.ip_address }}</span>
              </template>
              <template v-if="formatUserAgent(entry.user_agent)">
                <span class="text-muted/40">&middot;</span>
                <span>{{ formatUserAgent(entry.user_agent) }}</span>
              </template>
            </div>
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
            name="i-lucide-users"
            class="size-5 text-muted"
          />
        </div>
        <p class="text-sm font-medium mb-0.5">
          {{ hasActiveFilters ? 'No matching events' : 'No user events yet' }}
        </p>
        <p class="text-xs text-muted">
          {{ hasActiveFilters ? 'Try adjusting your filters' : 'User security events will appear here' }}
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
