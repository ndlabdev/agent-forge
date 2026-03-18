<script setup lang="ts">
import { useUserQuery } from '~/queries/useUser'

definePageMeta({ middleware: 'auth' })

const { data: userData, isLoading } = useUserQuery()
const user = computed(() => userData.value?.data)

const lastLogin = computed(() => {
  if (!user.value?.last_login_at) return 'Never'
  const d = new Date(user.value.last_login_at)
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
    + ' at ' + d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' })
})

// ── Modals ───────────────────────────────────────────────────
const showPasswordModal = ref(false)
const showRevokeModal = ref(false)
const showDeleteModal = ref(false)
const show2FASetupModal = ref(false)
const show2FADisableModal = ref(false)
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
          <div class="space-y-2">
            <USkeleton
              v-for="i in 5"
              :key="i"
              class="h-16 rounded-xl"
            />
          </div>
        </template>

        <template v-else-if="user">
          <SettingsNavGroups />

          <SettingsSecuritySection
            :has-password="user.has_password"
            :totp-enabled="user.totp_enabled"
            :last-login="lastLogin"
            @change-password="showPasswordModal = true"
            @revoke-sessions="showRevokeModal = true"
            @setup2-f-a="show2FASetupModal = true"
            @disable2-f-a="show2FADisableModal = true"
          />

          <SettingsDangerZone
            @delete-account="showDeleteModal = true"
          />
        </template>
      </div>

      <!-- Lazy-loaded modals for code-splitting -->
      <LazySettingsChangePasswordModal v-model:open="showPasswordModal" />
      <LazySettingsRevokeSessionsModal v-model:open="showRevokeModal" />
      <LazySettingsDeleteAccountModal
        v-model:open="showDeleteModal"
        :has-password="user?.has_password ?? false"
      />
      <LazySettingsTwoFactorSetupModal v-model:open="show2FASetupModal" />
      <LazySettingsTwoFactorDisableModal v-model:open="show2FADisableModal" />
    </template>
  </UDashboardPanel>
</template>
