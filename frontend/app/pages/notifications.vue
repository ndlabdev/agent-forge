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
              <UButton
                size="xs"
                :color="!unreadOnly ? 'primary' : 'neutral'"
                :variant="!unreadOnly ? 'solid' : 'ghost'"
                label="All"
                @click="unreadOnly = false"
              />
              <UButton
                size="xs"
                :color="unreadOnly ? 'primary' : 'neutral'"
                :variant="unreadOnly ? 'solid' : 'ghost'"
                @click="unreadOnly = true"
              >
                Unread
                <UBadge
                  v-if="unreadCount > 0"
                  :color="unreadOnly ? 'neutral' : 'error'"
                  variant="subtle"
                  size="xs"
                >
                  {{ unreadCount > 99 ? '99+' : unreadCount }}
                </UBadge>
              </UButton>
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
