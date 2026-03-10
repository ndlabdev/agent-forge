<script setup lang="ts">
import type { AdminUserEventOut, AdminAuditLogOut } from '~/types/admin'
import type { ApiResponse } from '~/types/api'
import { formatDateTimeFull, formatUserAgent } from '~/utils/formatters'
import { getAuditActionInfo } from '~/utils/constants'
import { queryKeys } from '~/queries/keys'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const activeTab = ref('user-events')

const { api } = useApi()

const { data: userEventsData, isLoading: isLoadingUserEvents } = useInfiniteQuery({
  queryKey: queryKeys.admin.userEvents({}),
  queryFn: ({ pageParam }) =>
    api<ApiResponse<AdminUserEventOut[]> & { meta: { next_cursor: string | null, total: number } }>('/admin/audit-logs/user-events', {
      params: { ...(pageParam ? { cursor: pageParam } : {}), limit: 20 }
    }),
  initialPageParam: undefined as string | undefined,
  getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
  staleTime: 30_000
})

const userEvents = computed(() => userEventsData.value?.pages.flatMap(p => p.data) ?? [])

const { data: adminActionsData, isLoading: isLoadingAdmin } = useInfiniteQuery({
  queryKey: queryKeys.admin.adminActions({}),
  queryFn: ({ pageParam }) =>
    api<ApiResponse<AdminAuditLogOut[]> & { meta: { next_cursor: string | null, total: number } }>('/admin/audit-logs/admin-actions', {
      params: { ...(pageParam ? { cursor: pageParam } : {}), limit: 20 }
    }),
  initialPageParam: undefined as string | undefined,
  getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
  staleTime: 30_000
})

const adminActions = computed(() => adminActionsData.value?.pages.flatMap(p => p.data) ?? [])
</script>

<template>
  <UDashboardPanel id="admin-audit-logs">
    <template #header>
      <UDashboardNavbar title="Audit Logs">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-4xl space-y-4">
        <!-- Tab Switcher -->
        <div class="flex gap-2">
          <UButton
            label="User Events"
            icon="i-lucide-users"
            size="sm"
            :variant="activeTab === 'user-events' ? 'solid' : 'ghost'"
            :color="activeTab === 'user-events' ? 'primary' : 'neutral'"
            @click="activeTab = 'user-events'"
          />
          <UButton
            label="Admin Actions"
            icon="i-lucide-shield"
            size="sm"
            :variant="activeTab === 'admin-actions' ? 'solid' : 'ghost'"
            :color="activeTab === 'admin-actions' ? 'primary' : 'neutral'"
            @click="activeTab = 'admin-actions'"
          />
        </div>

        <!-- User Events -->
        <template v-if="activeTab === 'user-events'">
          <div
            v-if="isLoadingUserEvents"
            class="space-y-2"
          >
            <USkeleton
              v-for="i in 5"
              :key="i"
              class="h-14 rounded-xl"
            />
          </div>

          <div
            v-else-if="userEvents.length"
            class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden"
          >
            <div
              v-for="entry in userEvents"
              :key="entry.id"
              class="flex items-center gap-3 px-4 py-3"
            >
              <div class="flex items-center justify-center size-8 rounded-lg bg-muted/50 shrink-0">
                <UIcon
                  :name="getAuditActionInfo(entry.action).icon"
                  class="size-4"
                  :class="getAuditActionInfo(entry.action).color"
                />
              </div>
              <div class="flex-1 min-w-0">
                <div class="flex items-center gap-2 flex-wrap">
                  <span class="text-sm font-medium">
                    {{ getAuditActionInfo(entry.action).label }}
                  </span>
                  <span class="text-xs text-muted font-mono">
                    {{ entry.user_email }}
                  </span>
                </div>
                <div class="flex items-center gap-2 mt-0.5 text-xs text-muted flex-wrap">
                  <span>{{ formatDateTimeFull(entry.created_at) }}</span>
                  <template v-if="entry.ip_address">
                    <span>&middot;</span>
                    <span class="font-mono">{{ entry.ip_address }}</span>
                  </template>
                  <template v-if="formatUserAgent(entry.user_agent)">
                    <span>&middot;</span>
                    <span>{{ formatUserAgent(entry.user_agent) }}</span>
                  </template>
                </div>
              </div>
            </div>
          </div>

          <div
            v-else
            class="rounded-xl border border-dashed border-default p-8 text-center"
          >
            <p class="text-sm text-muted">
              No user events found
            </p>
          </div>
        </template>

        <!-- Admin Actions -->
        <template v-if="activeTab === 'admin-actions'">
          <div
            v-if="isLoadingAdmin"
            class="space-y-2"
          >
            <USkeleton
              v-for="i in 5"
              :key="i"
              class="h-14 rounded-xl"
            />
          </div>

          <div
            v-else-if="adminActions.length"
            class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden"
          >
            <div
              v-for="entry in adminActions"
              :key="entry.id"
              class="flex items-center gap-3 px-4 py-3"
            >
              <div class="flex items-center justify-center size-8 rounded-lg bg-amber-100 dark:bg-amber-900/30 shrink-0">
                <UIcon
                  name="i-lucide-shield"
                  class="size-4 text-amber-500"
                />
              </div>
              <div class="flex-1 min-w-0">
                <div class="flex items-center gap-2 flex-wrap">
                  <span class="text-sm font-medium">
                    {{ entry.action }}
                  </span>
                  <UBadge
                    color="neutral"
                    variant="subtle"
                    size="xs"
                  >
                    {{ entry.target_type }}/{{ entry.target_id.slice(0, 8) }}
                  </UBadge>
                </div>
                <div class="flex items-center gap-2 mt-0.5 text-xs text-muted flex-wrap">
                  <span>by {{ entry.admin_email }}</span>
                  <span>&middot;</span>
                  <span>{{ formatDateTimeFull(entry.created_at) }}</span>
                  <template v-if="entry.ip_address">
                    <span>&middot;</span>
                    <span class="font-mono">{{ entry.ip_address }}</span>
                  </template>
                </div>
              </div>
            </div>
          </div>

          <div
            v-else
            class="rounded-xl border border-dashed border-default p-8 text-center"
          >
            <p class="text-sm text-muted">
              No admin actions recorded yet
            </p>
          </div>
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
