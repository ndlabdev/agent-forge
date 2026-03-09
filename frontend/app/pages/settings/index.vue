<script setup lang="ts">
import { useUserQuery } from '~/queries/useUser'
import { useCreditsQuery } from '~/queries/useCredits'

definePageMeta({ middleware: 'auth' })

const { data: userData, isLoading } = useUserQuery()
const { data: credits } = useCreditsQuery()
const user = computed(() => userData.value?.data)

const lastLogin = computed(() => {
  if (!user.value?.last_login_at) return 'Never'
  const d = new Date(user.value.last_login_at)
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
    + ' at ' + d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' })
})

// ── Modals ───────────────────────────────────────────────────
const showProfileModal = ref(false)
const showPasswordModal = ref(false)
const showRevokeModal = ref(false)
const showDeleteModal = ref(false)
</script>

<template>
  <UDashboardPanel id="settings">
    <template #header>
      <UDashboardNavbar title="Settings">
        <template #leading>
          <UDashboardSidebarCollapse />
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
          <USkeleton class="h-px w-full" />
          <div class="space-y-2">
            <USkeleton
              v-for="i in 5"
              :key="i"
              class="h-16 rounded-xl"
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

          <SettingsNavGroups />

          <SettingsSecuritySection
            :has-password="!user.oauth_provider"
            :last-login="lastLogin"
            @change-password="showPasswordModal = true"
            @revoke-sessions="showRevokeModal = true"
          />

          <SettingsDangerZone
            @delete-account="showDeleteModal = true"
          />
        </template>
      </div>

      <!-- Lazy-loaded modals for code-splitting -->
      <LazySettingsEditProfileModal v-model:open="showProfileModal" />
      <LazySettingsChangePasswordModal v-model:open="showPasswordModal" />
      <LazySettingsRevokeSessionsModal v-model:open="showRevokeModal" />
      <LazySettingsDeleteAccountModal
        v-model:open="showDeleteModal"
        :has-password="!user?.oauth_provider"
      />
    </template>
  </UDashboardPanel>
</template>
