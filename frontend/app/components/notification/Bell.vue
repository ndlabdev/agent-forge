<script setup lang="ts">
import {
  NOTIFICATION_EVENT_COLORS,
  NOTIFICATION_EVENT_LABELS,
  NOTIFICATION_EVENT_ICONS,
  NOTIFICATION_EVENT_ICON_CLASSES
} from '~/utils/constants'
import {
  useNotificationsQuery,
  useUnreadCountQuery,
  useMarkReadMutation,
  useMarkAllReadMutation
} from '~/queries/useNotifications'

const open = ref(false)

const { data: unreadData } = useUnreadCountQuery()
const { data: listData, isLoading } = useNotificationsQuery()
const { mutateAsync: markReadAsync } = useMarkReadMutation()
const { mutateAsync: markAllReadAsync } = useMarkAllReadMutation()

const unreadCount = computed(() => unreadData.value?.data?.count ?? 0)
const notifications = computed(() => listData.value?.pages[0]?.data ?? [])
const total = computed(() => listData.value?.pages[0]?.meta?.total ?? 0)

const toast = useToast()

async function onMarkRead(id: string) {
  try {
    await markReadAsync(id)
  } catch (err) {
    toast.add({ title: 'Failed to mark as read', description: getErrorMessage(err), color: 'error' })
  }
}

async function onMarkAllRead() {
  try {
    await markAllReadAsync()
  } catch (err) {
    toast.add({ title: 'Failed to mark all as read', description: getErrorMessage(err), color: 'error' })
  }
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
        :aria-label="unreadCount ? `Notifications, ${unreadCount} unread` : 'Notifications'"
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
            class="px-4 py-3 transition-colors"
            :class="!n.is_read
              ? 'bg-primary-50/50 dark:bg-primary-950/20 cursor-pointer hover:bg-primary-50/70 dark:hover:bg-primary-950/30'
              : 'hover:bg-muted/30'
            "
            @click="!n.is_read ? onMarkRead(n.id) : undefined"
          >
            <div class="flex items-start gap-2.5">
              <div
                class="flex items-center justify-center size-7 rounded-md shrink-0 mt-0.5"
                :class="NOTIFICATION_EVENT_ICON_CLASSES[n.event] ?? 'text-muted bg-muted/50'"
              >
                <UIcon
                  :name="NOTIFICATION_EVENT_ICONS[n.event] ?? 'i-lucide-bell'"
                  class="size-3.5"
                />
              </div>
              <div class="flex-1 min-w-0">
                <div class="flex items-center gap-2">
                  <UBadge
                    :color="NOTIFICATION_EVENT_COLORS[n.event] ?? 'neutral'"
                    variant="subtle"
                    size="xs"
                  >
                    {{ NOTIFICATION_EVENT_LABELS[n.event] ?? n.event }}
                  </UBadge>
                  <span class="text-xs text-muted ml-auto whitespace-nowrap">
                    {{ formatTimeAgo(n.created_at) }}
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
          </div>
        </div>

        <div
          v-if="total > 0"
          class="flex justify-center py-2 border-t border-default"
        >
          <NuxtLink
            to="/notifications"
            class="text-xs text-primary font-medium"
            @click="open = false"
          >
            See all notifications
          </NuxtLink>
        </div>
      </div>
    </template>
  </UPopover>
</template>
