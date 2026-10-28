<script setup lang="ts">
import { useUserQuery, useUpdateProfileMutation, useSendTestEmailMutation } from '~/queries/useUser'
import { getErrorMessage } from '~/utils/error'

const toast = useToast()
const { data: userData, isLoading } = useUserQuery()
const user = computed(() => userData.value?.data)
const { mutateAsync: updateProfile, isPending } = useUpdateProfileMutation()
const { mutateAsync: sendTestEmail, isPending: isSendingTest } = useSendTestEmailMutation()

async function toggleEmailNotifications(value: boolean) {
  try {
    await updateProfile({ email_notifications: value })
    toast.add({
      title: value ? 'Email notifications enabled' : 'Email notifications disabled',
      color: 'success'
    })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to update', description: getErrorMessage(err), color: 'error' })
  }
}

async function updateDigest(value: string) {
  try {
    await updateProfile({ email_digest: value as 'off' | 'daily' | 'weekly' })
    toast.add({
      title: value === 'off' ? 'Email digest disabled' : `${value.charAt(0).toUpperCase() + value.slice(1)} digest enabled`,
      color: 'success'
    })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to update', description: getErrorMessage(err), color: 'error' })
  }
}

async function updateReport(value: string) {
  try {
    await updateProfile({ email_report_frequency: value as 'off' | 'weekly' | 'monthly' })
    toast.add({
      title: value === 'off' ? 'Reports disabled' : `${value.charAt(0).toUpperCase() + value.slice(1)} report enabled`,
      color: 'success'
    })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to update', description: getErrorMessage(err), color: 'error' })
  }
}

async function handleSendTestEmail() {
  try {
    await sendTestEmail()
    toast.add({ title: 'Test email sent', description: 'Check your inbox for the test email.', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to send', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <div>
    <SettingsPageHeader
      title="Notifications"
      description="What the app shows you, and what reaches you by email or push."
      scope="Only you"
    />
    <div class="max-w-2xl space-y-6">
      <!-- Loading -->
      <template v-if="isLoading">
        <USkeleton class="h-20 rounded-xl" />
        <USkeleton class="h-40 rounded-xl" />
      </template>

      <template v-else-if="user">
        <SettingsNotificationInApp />

        <SettingsNotificationEmailToggle
          :user="user"
          :is-pending="isPending"
          @toggle="toggleEmailNotifications"
        />

        <SettingsNotificationPushToggle />

        <SettingsNotificationDigestSelector
          :user="user"
          :is-pending="isPending"
          @select="updateDigest"
        />

        <SettingsNotificationReportSelector
          :user="user"
          :is-pending="isPending"
          @select="updateReport"
        />

        <SettingsNotificationTestEmail
          :user="user"
          :is-sending="isSendingTest"
          @send="handleSendTestEmail"
        />

        <SettingsNotificationAgentSettingsInfo />

        <SettingsNotificationHistoryLink />
      </template>
    </div>
  </div>
</template>
