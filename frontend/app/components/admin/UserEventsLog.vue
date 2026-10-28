<script setup lang="ts">
import type { AdminUserEventOut } from '~/types/admin'
import type { ApiResponse } from '~/types/api'
import type { AuditItem } from '~/types/settings'
import { queryKeys } from '~/queries/keys'

// The same catalogue as Settings › Audit log (backend utils/audit.KINDS).
const GROUP_OPTIONS = [
  { label: 'Security', value: 'security' },
  { label: 'Sign-ins', value: 'signin' },
  { label: 'Tools', value: 'tools' },
  { label: 'Agents', value: 'agents' },
  { label: 'Prompts', value: 'prompts' },
  { label: 'Organization', value: 'org' }
]

const filterEmail = ref('')
const debouncedEmail = refDebounced(filterEmail, 400)
const filterGroup = ref<string | undefined>()

const hasActiveFilters = computed(() => !!filterEmail.value || filterGroup.value !== undefined)

function clearFilters() {
  filterEmail.value = ''
  filterGroup.value = undefined
}

const { api } = useApi()

const queryParams = computed(() => ({
  ...(debouncedEmail.value ? { search: debouncedEmail.value } : {}),
  ...(filterGroup.value ? { group: filterGroup.value } : {})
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
function asItem(e: AdminUserEventOut): AuditItem {
  return { ...e, count: 1, first_at: e.created_at, day: e.created_at.slice(0, 10) }
}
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
        size="md"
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
          aria-label="Search by email"
          class="flex-1 min-w-48"
        />
        <USelect
          :model-value="filterGroup"
          :items="GROUP_OPTIONS"
          value-key="value"
          placeholder="All groups"
          aria-label="Group"
          :ui="{ placeholder: 'text-toned' }"
          class="w-48"
          @update:model-value="filterGroup = $event || undefined"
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
      <ul
        v-else-if="events.length"
        class="divide-y divide-default"
      >
        <SettingsAuditRow
          v-for="entry in events"
          :key="entry.id"
          :item="asItem(entry)"
          :who="entry.user_email"
        />
      </ul>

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
