<script setup lang="ts">
import { useMarkAllReadMutation, useMarkReadMutation, useNotificationsQuery, useUnreadCountQuery } from '~/queries/useNotifications'
import { getErrorMessage } from '~/utils/error'

/** The bell, on every page (the sidebar's top; docs/NOTIFICATIONS_PLAN.md Q5):
 * what needs you first, then the latest, each one click from where it leads. */
const open = ref(false)
const toast = useToast()

const count = useUnreadCountQuery()
const unread = computed(() => count.data.value?.data?.count ?? 0)
const needs = computed(() => count.data.value?.data?.needs ?? 0)
// Only while the popover is open.
const needsQ = useNotificationsQuery({ group: 'needs', unread_only: true }, 4, open)
const latestQ = useNotificationsQuery({}, 6, open)
const needsItems = computed(() => needsQ.data.value?.pages[0]?.data ?? [])
const needsIds = computed(() => new Set(needsItems.value.map(n => n.id)))
const latest = computed(() => (latestQ.data.value?.pages[0]?.data ?? []).filter(n => !needsIds.value.has(n.id)).slice(0, 5))

const markRead = useMarkReadMutation()
const markAll = useMarkAllReadMutation()
async function onRead(ids: string[]) {
  try {
    await markRead.mutateAsync(ids)
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t mark it read', description: getErrorMessage(err, ''), color: 'error' })
  }
}
async function onReadAll() {
  try {
    await markAll.mutateAsync(undefined)
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t mark them read', description: getErrorMessage(err, ''), color: 'error' })
  }
}
const label = computed(() => unread.value
  ? `Notifications: ${unread.value} unread${needs.value ? `, ${needs.value} need you` : ''}`
  : 'Notifications')
</script>

<template>
  <UPopover
    v-model:open="open"
    :content="{ align: 'start', side: 'bottom' }"
  >
    <UChip
      :show="unread > 0"
      :text="unread > 99 ? '99+' : String(unread)"
      size="2xl"
      :color="needs ? 'error' : 'primary'"
    >
      <UButton
        icon="i-lucide-bell"
        color="neutral"
        variant="ghost"
        size="sm"
        :aria-label="label"
        data-testid="notification-bell"
      />
    </UChip>

    <template #content>
      <div
        class="primary-aa w-[min(24rem,calc(100vw-2rem))] max-h-[70vh] overflow-y-auto"
        data-testid="notification-popover"
      >
        <div class="flex items-center justify-between gap-2 px-4 py-3 border-b border-default">
          <span class="font-semibold">Notifications</span>
          <UButton
            v-if="unread > 0"
            variant="link"
            size="xs"
            label="Mark all read"
            :loading="markAll.isPending.value"
            @click="onReadAll"
          />
        </div>

        <template v-if="needsItems.length">
          <p class="flex items-center gap-1.5 px-4 pt-3 pb-1 text-xs font-semibold uppercase tracking-wide text-highlighted">
            <span
              class="size-2 rounded-full bg-error"
              aria-hidden="true"
            />
            Needs you · {{ needs }}
          </p>
          <ul class="divide-y divide-default">
            <NotificationItem
              v-for="n in needsItems"
              :key="n.id"
              :notification="n"
              compact
              @read="onRead"
              @click="open = false"
            />
          </ul>
        </template>

        <p class="px-4 pt-3 pb-1 text-xs font-semibold uppercase tracking-wide text-toned">
          Latest
        </p>
        <div
          v-if="latestQ.isLoading.value"
          class="px-4 pb-3 space-y-2"
        >
          <USkeleton
            v-for="i in 3"
            :key="i"
            class="h-10"
          />
        </div>
        <p
          v-else-if="!latest.length && !needsItems.length"
          class="px-4 pb-4 text-sm text-toned"
        >
          Nothing yet.
        </p>
        <ul
          v-else
          class="divide-y divide-default"
        >
          <NotificationItem
            v-for="n in latest"
            :key="n.id"
            :notification="n"
            compact
            @read="onRead"
            @click="open = false"
          />
        </ul>

        <div class="border-t border-default px-4 py-2.5 flex justify-between gap-2">
          <UButton
            to="/notifications"
            variant="link"
            size="sm"
            label="See all"
            class="px-0"
            @click="open = false"
          />
          <UButton
            to="/settings/notifications"
            variant="link"
            color="neutral"
            size="sm"
            label="Settings"
            class="px-0"
            @click="open = false"
          />
        </div>
      </div>
    </template>
  </UPopover>
</template>
