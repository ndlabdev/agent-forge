<script setup lang="ts">
import { NOTIFICATION_EVENT_COLORS, NOTIFICATION_EVENT_LABELS } from '~/utils/constants'
import {
  useNotificationsQuery,
  useUnreadCountQuery,
  useMarkReadMutation,
  useMarkAllReadMutation,
} from '~/queries/useNotifications'

definePageMeta({ middleware: 'auth' })

const unreadOnly = ref(false)

const { data: unreadData } = useUnreadCountQuery()
const {
  data: listData,
  isLoading,
  hasNextPage,
  isFetchingNextPage,
  fetchNextPage
} = useNotificationsQuery(unreadOnly)
const markRead = useMarkReadMutation()
const markAllRead = useMarkAllReadMutation()

const unreadCount = computed(() => unreadData.value?.data?.count ?? 0)
const notifications = computed(() => listData.value?.pages.flatMap(p => p.data) ?? [])
const total = computed(() => listData.value?.pages[0]?.meta?.total ?? 0)

const filterItems = [
  { label: 'All', value: false },
  { label: 'Unread', value: true }
]

async function onMarkRead(id: string) {
  await markRead.mutateAsync(id)
}

async function onMarkAllRead() {
  await markAllRead.mutateAsync()
}
</script>

<template>
  <UDashboardPanel id="notifications">
    <template #header>
      <UDashboardNavbar title="Notifications">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            v-if="unreadCount > 0"
            icon="i-lucide-check-check"
            color="neutral"
            variant="outline"
            @click="onMarkAllRead"
          >
            Mark all read
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-5">
        <!-- Loading -->
        <div
          v-if="isLoading"
          class="space-y-3"
        >
          <div class="flex gap-2">
            <USkeleton
              v-for="i in 2"
              :key="i"
              class="h-8 w-20 rounded-full"
            />
          </div>
          <USkeleton
            v-for="i in 5"
            :key="i"
            class="h-20 rounded-xl"
          />
        </div>

        <!-- Empty -->
        <CommonEmptyState
          v-else-if="total === 0 && !unreadOnly"
          icon="i-lucide-bell-off"
          title="No notifications yet"
          description="Notifications will appear here when your agents complete runs."
        />

        <!-- Content -->
        <template v-else>
          <!-- Filter -->
          <div class="flex items-center gap-2">
            <UButton
              v-for="item in filterItems"
              :key="String(item.value)"
              :color="unreadOnly === item.value ? 'primary' : 'neutral'"
              :variant="unreadOnly === item.value ? 'solid' : 'outline'"
              size="sm"
              @click="unreadOnly = item.value"
            >
              {{ item.label }}
              <template v-if="item.value && unreadCount > 0">
                <UBadge
                  :label="String(unreadCount)"
                  color="error"
                  size="xs"
                  class="ml-1"
                />
              </template>
            </UButton>
          </div>

          <!-- List -->
          <div
            v-if="notifications.length > 0"
            class="space-y-2"
          >
            <div
              v-for="n in notifications"
              :key="n.id"
              class="p-4 rounded-xl border border-default hover:bg-elevated/50 cursor-pointer transition-colors"
              :class="{ 'bg-primary-50/50 dark:bg-primary-950/20 border-primary-200 dark:border-primary-800': !n.is_read }"
              @click="!n.is_read && onMarkRead(n.id)"
            >
              <div class="flex items-start gap-3">
                <div class="flex-1 min-w-0">
                  <div class="flex items-center gap-2 mb-1">
                    <UBadge
                      :color="NOTIFICATION_EVENT_COLORS[n.event] ?? 'neutral'"
                      variant="subtle"
                      size="xs"
                    >
                      {{ NOTIFICATION_EVENT_LABELS[n.event] ?? n.event }}
                    </UBadge>
                    <span class="text-xs text-muted">
                      {{ formatTimeAgo(n.created_at) }}
                    </span>
                    <span
                      v-if="!n.is_read"
                      class="w-2 h-2 rounded-full bg-primary shrink-0"
                    />
                  </div>
                  <p class="text-sm font-medium">
                    {{ n.title }}
                  </p>
                  <p class="text-sm text-muted mt-0.5">
                    {{ n.body }}
                  </p>
                </div>
                <NuxtLink
                  v-if="n.run_id"
                  :to="`/runs/${n.run_id}`"
                  @click.stop
                >
                  <UButton
                    icon="i-lucide-external-link"
                    color="neutral"
                    variant="ghost"
                    size="xs"
                  />
                </NuxtLink>
              </div>
            </div>
          </div>

          <!-- No results for unread filter -->
          <div
            v-if="notifications.length === 0 && unreadOnly"
            class="text-center py-12"
          >
            <UIcon
              name="i-lucide-check-circle"
              class="w-10 h-10 text-muted mx-auto mb-3"
            />
            <p class="text-sm text-muted">
              All caught up! No unread notifications.
            </p>
            <UButton
              class="mt-3"
              color="neutral"
              variant="outline"
              size="sm"
              @click="unreadOnly = false"
            >
              View all
            </UButton>
          </div>

          <!-- Load more -->
          <div
            v-if="hasNextPage"
            class="flex justify-center pt-2"
          >
            <UButton
              variant="outline"
              color="neutral"
              :loading="isFetchingNextPage"
              icon="i-lucide-chevrons-down"
              @click="fetchNextPage()"
            >
              Load more
            </UButton>
          </div>
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
