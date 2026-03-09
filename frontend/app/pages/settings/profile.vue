<script setup lang="ts">
import { useUserQuery } from '~/queries/useUser'
import { useCreditsQuery } from '~/queries/useCredits'

definePageMeta({ middleware: 'auth' })

const { data: userData, isLoading } = useUserQuery()
const { data: credits } = useCreditsQuery()
const user = computed(() => userData.value?.data)

const showProfileModal = ref(false)
</script>

<template>
  <UDashboardPanel id="profile">
    <template #header>
      <UDashboardNavbar title="Profile">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/settings"
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="ghost"
            size="sm"
          >
            Settings
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-2xl space-y-8">
        <!-- Skeleton -->
        <template v-if="isLoading">
          <div class="flex items-center gap-4">
            <USkeleton class="size-16 rounded-full" />
            <div class="flex-1 space-y-2">
              <USkeleton class="h-5 w-40 rounded-md" />
              <USkeleton class="h-4 w-56 rounded-md" />
            </div>
          </div>
          <div class="space-y-px">
            <USkeleton
              v-for="i in 5"
              :key="i"
              class="h-12 rounded-xl"
            />
          </div>
        </template>

        <template v-else-if="user">
          <SettingsProfileHeader
            :user="user"
            @edit="showProfileModal = true"
          />

          <SettingsAccountOverview
            :user="user"
            :credits="credits ?? 0"
          />
        </template>
      </div>

      <LazySettingsEditProfileModal v-model:open="showProfileModal" />
    </template>
  </UDashboardPanel>
</template>
