<script setup lang="ts">
import {
  useUnreadCountQuery,
  useMarkAllReadMutation
} from '~/queries/useNotifications'

definePageMeta({ middleware: 'auth' })

const unreadOnly = ref(false)

const { data: unreadData } = useUnreadCountQuery()
const { mutateAsync: markAllReadAsync, isPending: isMarkingAllRead } = useMarkAllReadMutation()

const unreadCount = computed(() => unreadData.value?.data?.count ?? 0)

async function onMarkAllRead() {
  await markAllReadAsync()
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
          <div class="flex items-center gap-2">
            <!-- Filter tabs -->
            <div class="flex items-center rounded-lg border border-default bg-default p-0.5">
              <button
                class="px-3 py-1 text-xs font-medium rounded-md transition-colors"
                :class="!unreadOnly
                  ? 'bg-primary text-white shadow-sm'
                  : 'text-muted hover:text-default'
                "
                @click="unreadOnly = false"
              >
                All
              </button>
              <button
                class="px-3 py-1 text-xs font-medium rounded-md transition-colors flex items-center gap-1.5"
                :class="unreadOnly
                  ? 'bg-primary text-white shadow-sm'
                  : 'text-muted hover:text-default'
                "
                @click="unreadOnly = true"
              >
                Unread
                <span
                  v-if="unreadCount > 0"
                  class="inline-flex items-center justify-center size-4.5 rounded-full text-[10px] font-bold tabular-nums"
                  :class="unreadOnly
                    ? 'bg-white/20 text-white'
                    : 'bg-red-100 dark:bg-red-900/40 text-red-600 dark:text-red-400'
                  "
                >
                  {{ unreadCount > 99 ? '99+' : unreadCount }}
                </span>
              </button>
            </div>

            <!-- Mark all read -->
            <UButton
              v-if="unreadCount > 0"
              icon="i-lucide-check-check"
              color="neutral"
              variant="ghost"
              size="sm"
              :loading="isMarkingAllRead"
              @click="onMarkAllRead"
            >
              Mark all read
            </UButton>
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-3xl">
        <NotificationList
          :unread-only="unreadOnly"
          @show-all="unreadOnly = false"
        />
      </div>
    </template>
  </UDashboardPanel>
</template>
