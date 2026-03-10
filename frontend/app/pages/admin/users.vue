<script setup lang="ts">
import { useAdminUsersQuery, useAdminUpdateUserMutation } from '~/queries/useAdmin'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const toast = useToast()

const search = ref('')
const searchDebounced = refDebounced(search, 400)
const tierFilter = ref<string | undefined>()
const statusFilter = ref<string | undefined>()

const params = computed(() => ({
  ...(searchDebounced.value ? { search: searchDebounced.value } : {}),
  ...(tierFilter.value ? { tier: tierFilter.value } : {}),
  ...(statusFilter.value !== undefined ? { is_active: statusFilter.value === 'active' } : {})
}))

const { data, isLoading, hasNextPage, fetchNextPage, isFetchingNextPage } = useAdminUsersQuery(params)
const users = computed(() => data.value?.pages.flatMap(p => p.data) ?? [])
const total = computed(() => data.value?.pages[0]?.meta?.total ?? 0)

const { mutateAsync: updateUser, isPending: isUpdating } = useAdminUpdateUserMutation()

const editingUser = ref<string | null>(null)

async function toggleActive(userId: string, currentActive: boolean) {
  try {
    await updateUser({ userId, data: { is_active: !currentActive } })
    toast.add({ title: currentActive ? 'User banned' : 'User unbanned', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed', description: getErrorMessage(err), color: 'error' })
  }
}

async function changeTier(userId: string, tier: string) {
  try {
    await updateUser({ userId, data: { tier } })
    toast.add({ title: `Tier changed to ${tier}`, color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed', description: getErrorMessage(err), color: 'error' })
  }
}

const tierOptions = [
  { label: 'All Tiers', value: undefined },
  { label: 'Free', value: 'free' },
  { label: 'Pro', value: 'pro' },
  { label: 'Business', value: 'business' }
]

const statusOptions = [
  { label: 'All Status', value: undefined },
  { label: 'Active', value: 'active' },
  { label: 'Banned', value: 'banned' }
]
</script>

<template>
  <UDashboardPanel id="admin-users">
    <template #header>
      <UDashboardNavbar title="User Management">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-5xl space-y-4">
        <!-- Filters -->
        <div class="flex items-center gap-3 flex-wrap">
          <UInput
            v-model="search"
            icon="i-lucide-search"
            placeholder="Search by email or name..."
            class="flex-1 min-w-48"
            size="sm"
          />
          <USelect
            :model-value="tierFilter"
            :items="tierOptions"
            value-key="value"
            placeholder="Tier"
            size="sm"
            class="w-32"
            @update:model-value="tierFilter = $event"
          />
          <USelect
            :model-value="statusFilter"
            :items="statusOptions"
            value-key="value"
            placeholder="Status"
            size="sm"
            class="w-32"
            @update:model-value="statusFilter = $event"
          />
          <UBadge
            v-if="total"
            color="neutral"
            variant="subtle"
            size="sm"
          >
            {{ total }} users
          </UBadge>
        </div>

        <!-- Loading -->
        <div
          v-if="isLoading"
          class="space-y-2"
        >
          <USkeleton
            v-for="i in 8"
            :key="i"
            class="h-16 rounded-xl"
          />
        </div>

        <!-- Users List -->
        <div
          v-else-if="users.length"
          class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden"
        >
          <div
            v-for="user in users"
            :key="user.id"
            class="flex items-center gap-3 px-4 py-3 sm:px-5"
          >
            <!-- Avatar -->
            <div
              class="flex items-center justify-center size-9 rounded-full shrink-0 text-xs font-bold"
              :class="user.is_active
                ? 'bg-primary-100 dark:bg-primary-900/30 text-primary'
                : 'bg-red-100 dark:bg-red-900/30 text-red-500'"
            >
              {{ (user.name || user.email).charAt(0).toUpperCase() }}
            </div>

            <!-- Info -->
            <div class="flex-1 min-w-0">
              <div class="flex items-center gap-2 flex-wrap">
                <span class="text-sm font-medium truncate">
                  {{ user.name || user.email }}
                </span>
                <UBadge
                  :color="user.tier === 'business' ? 'info' : user.tier === 'pro' ? 'primary' : 'neutral'"
                  variant="subtle"
                  size="xs"
                >
                  {{ user.tier }}
                </UBadge>
                <UBadge
                  v-if="user.is_admin"
                  color="warning"
                  variant="subtle"
                  size="xs"
                >
                  Admin
                </UBadge>
                <UBadge
                  v-if="!user.is_active"
                  color="error"
                  variant="subtle"
                  size="xs"
                >
                  Banned
                </UBadge>
              </div>
              <div class="flex items-center gap-2 mt-0.5 text-xs text-muted flex-wrap">
                <span class="font-mono">{{ user.email }}</span>
                <span>&middot;</span>
                <span>{{ user.credits }} credits</span>
                <span>&middot;</span>
                <span>{{ user.total_agents }} agents</span>
                <span>&middot;</span>
                <span>{{ user.total_runs }} runs</span>
              </div>
            </div>

            <!-- Actions -->
            <div class="flex items-center gap-1 shrink-0">
              <UTooltip :text="user.is_active ? 'Ban user' : 'Unban user'">
                <UButton
                  :icon="user.is_active ? 'i-lucide-ban' : 'i-lucide-check-circle'"
                  size="xs"
                  variant="ghost"
                  :color="user.is_active ? 'error' : 'success'"
                  :loading="isUpdating && editingUser === user.id"
                  @click="editingUser = user.id; toggleActive(user.id, user.is_active)"
                />
              </UTooltip>

              <UDropdownMenu
                :items="[
                  [
                    { label: 'Set Free', icon: 'i-lucide-circle-user', onSelect: () => changeTier(user.id, 'free'), disabled: user.tier === 'free' },
                    { label: 'Set Pro', icon: 'i-lucide-crown', onSelect: () => changeTier(user.id, 'pro'), disabled: user.tier === 'pro' },
                    { label: 'Set Business', icon: 'i-lucide-gem', onSelect: () => changeTier(user.id, 'business'), disabled: user.tier === 'business' }
                  ]
                ]"
              >
                <UButton
                  icon="i-lucide-more-vertical"
                  size="xs"
                  variant="ghost"
                  color="neutral"
                />
              </UDropdownMenu>
            </div>
          </div>
        </div>

        <!-- Empty -->
        <div
          v-else
          class="rounded-xl border border-dashed border-default p-8 text-center"
        >
          <UIcon
            name="i-lucide-users"
            class="size-8 text-muted mx-auto"
          />
          <p class="text-sm font-medium mt-3">
            No users found
          </p>
          <p class="text-xs text-muted mt-1">
            Try adjusting your search or filters
          </p>
        </div>

        <!-- Load More -->
        <div
          v-if="hasNextPage"
          class="flex justify-center"
        >
          <UButton
            label="Load more"
            icon="i-lucide-chevron-down"
            variant="ghost"
            color="neutral"
            :loading="isFetchingNextPage"
            @click="fetchNextPage()"
          />
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
