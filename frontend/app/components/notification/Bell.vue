<script setup lang="ts">
import { NOTIFICATION_EVENT_COLORS, NOTIFICATION_EVENT_LABELS } from '~/utils/constants'
import {
  useNotificationsQuery,
  useUnreadCountQuery,
  useMarkReadMutation,
  useMarkAllReadMutation,
} from '~/queries/useNotifications'

const open = ref(false)
const page = ref(1)

const { data: unreadData } = useUnreadCountQuery()
const { data: listData, isLoading, refetch } = useNotificationsQuery(page)
const markRead = useMarkReadMutation()
const markAllRead = useMarkAllReadMutation()

watch(open, (val) => {
  if (val) {
    page.value = 1
    refetch()
  }
})

const unreadCount = computed(() => unreadData.value?.data?.count ?? 0)
const notifications = computed(() => listData.value?.data ?? [])
const total = computed(() => listData.value?.meta?.total ?? 0)
const totalPages = computed(() => Math.ceil(total.value / 20))

async function onMarkRead(id: string) {
  await markRead.mutateAsync(id)
}

async function onMarkAllRead() {
  await markAllRead.mutateAsync()
}

function formatTime(dateStr: string) {
  const date = new Date(dateStr)
  const now = new Date()
  const diff = now.getTime() - date.getTime()
  const minutes = Math.floor(diff / 60_000)
  if (minutes < 1) return 'Just now'
  if (minutes < 60) return `${minutes}m ago`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours}h ago`
  const days = Math.floor(hours / 24)
  return `${days}d ago`
}
</script>

<template>
  <UPopover v-model:open="open">
    <UChip
      :show="unreadCount > 0"
      :text="unreadCount > 99 ? '99+' : String(unreadCount)"
      size="lg"
      color="error"
    >
      <UButton
        icon="i-lucide-bell"
        color="neutral"
        variant="ghost"
        size="sm"
      />
    </UChip>

    <template #content>
      <div class="w-80">
        <div class="flex items-center justify-between px-4 py-3 border-b border-default">
          <span class="text-sm font-semibold">Notifications</span>
          <UButton
            v-if="unreadCount > 0"
            variant="link"
            size="xs"
            @click="onMarkAllRead"
          >
            Mark all read
          </UButton>
        </div>

        <div
          v-if="isLoading"
          class="p-4 space-y-3"
        >
          <USkeleton
            v-for="i in 3"
            :key="i"
            class="h-12 w-full rounded"
          />
        </div>

        <div
          v-else-if="notifications.length === 0"
          class="p-6 text-center text-sm text-muted"
        >
          No notifications yet
        </div>

        <div
          v-else
          class="max-h-80 overflow-y-auto divide-y divide-default"
        >
          <div
            v-for="n in notifications"
            :key="n.id"
            class="px-4 py-3 hover:bg-elevated/50 cursor-pointer transition-colors"
            :class="{ 'bg-primary-50/50 dark:bg-primary-950/20': !n.is_read }"
            @click="!n.is_read && onMarkRead(n.id)"
          >
            <div class="flex items-start gap-2">
              <UBadge
                :color="(NOTIFICATION_EVENT_COLORS[n.event] as any) ?? 'neutral'"
                variant="subtle"
                size="xs"
              >
                {{ NOTIFICATION_EVENT_LABELS[n.event] ?? n.event }}
              </UBadge>
              <span class="text-xs text-muted ml-auto whitespace-nowrap">
                {{ formatTime(n.created_at) }}
              </span>
            </div>
            <p class="text-sm font-medium mt-1 truncate">
              {{ n.title }}
            </p>
            <p class="text-xs text-muted truncate">
              {{ n.body }}
            </p>
            <NuxtLink
              v-if="n.run_id"
              :to="`/runs/${n.run_id}`"
              class="text-xs text-primary mt-1 inline-block"
              @click.stop="open = false"
            >
              View run
            </NuxtLink>
          </div>
        </div>

        <div
          v-if="totalPages > 1"
          class="flex justify-center py-2 border-t border-default"
        >
          <UPagination
            v-model:page="page"
            :total="total"
            :items-per-page="20"
            size="xs"
          />
        </div>
      </div>
    </template>
  </UPopover>
</template>
