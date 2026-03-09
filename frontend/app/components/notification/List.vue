<script setup lang="ts">
import {
  useNotificationsQuery,
  useMarkReadMutation
} from '~/queries/useNotifications'

const props = defineProps<{
  unreadOnly: boolean
}>()

const unreadOnlyRef = toRef(props, 'unreadOnly')

const {
  data: listData,
  isLoading,
  hasNextPage,
  isFetchingNextPage,
  fetchNextPage
} = useNotificationsQuery(unreadOnlyRef)
const markRead = useMarkReadMutation()

const emit = defineEmits<{
  showAll: []
}>()

const notifications = computed(() => listData.value?.pages.flatMap(p => p.data) ?? [])
const total = computed(() => listData.value?.pages[0]?.meta?.total ?? 0)

async function onMarkRead(id: string) {
  await markRead.mutateAsync(id)
}

function handleFetchNext() {
  void fetchNextPage()
}
</script>

<template>
  <!-- Loading -->
  <div
    v-if="isLoading"
    class="space-y-px"
  >
    <div
      v-for="i in 6"
      :key="i"
      class="flex items-center gap-4 px-4 py-4"
    >
      <USkeleton class="size-9 rounded-lg shrink-0" />
      <div class="flex-1 space-y-2">
        <USkeleton class="h-3.5 w-1/3 rounded" />
        <USkeleton class="h-3 w-2/3 rounded" />
      </div>
      <USkeleton class="h-3 w-16 rounded" />
    </div>
  </div>

  <!-- Empty state (no notifications at all) -->
  <div
    v-else-if="total === 0 && !unreadOnly"
    class="flex flex-col items-center justify-center py-24"
  >
    <div class="flex items-center justify-center size-14 rounded-2xl bg-muted/50 mb-4">
      <UIcon
        name="i-lucide-bell-off"
        class="size-7 text-muted"
      />
    </div>
    <p class="text-sm font-medium">
      No notifications yet
    </p>
    <p class="text-xs text-muted mt-1">
      Notifications will appear here when your agents complete runs.
    </p>
  </div>

  <template v-else>
    <!-- Notification list -->
    <div
      v-if="notifications.length > 0"
      class="rounded-xl border border-default bg-default overflow-hidden divide-y divide-default"
    >
      <NotificationItem
        v-for="n in notifications"
        :key="n.id"
        :notification="n"
        @mark-read="onMarkRead"
      />
    </div>

    <!-- No unread results -->
    <div
      v-if="notifications.length === 0 && unreadOnly"
      class="flex flex-col items-center justify-center py-24"
    >
      <div class="flex items-center justify-center size-14 rounded-2xl bg-emerald-100 dark:bg-emerald-900/30 mb-4">
        <UIcon
          name="i-lucide-circle-check"
          class="size-7 text-emerald-500 dark:text-emerald-400"
        />
      </div>
      <p class="text-sm font-medium">
        All caught up!
      </p>
      <p class="text-xs text-muted mt-1">
        No unread notifications.
      </p>
      <UButton
        class="mt-4"
        color="neutral"
        variant="soft"
        size="sm"
        @click="emit('showAll')"
      >
        View all notifications
      </UButton>
    </div>

    <!-- Load more -->
    <div
      v-if="hasNextPage"
      class="flex justify-center pt-4"
    >
      <UButton
        variant="soft"
        color="neutral"
        size="sm"
        :loading="isFetchingNextPage"
        icon="i-lucide-chevrons-down"
        @click="handleFetchNext"
      >
        Load more
      </UButton>
    </div>
  </template>
</template>
