<script setup lang="ts">
import { useUserQuery, useUpdateProfileMutation, useSendTestEmailMutation } from '~/queries/useUser'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth' })

const toast = useToast()
const { data: userData, isLoading } = useUserQuery()
const user = computed(() => userData.value?.data)
const { mutateAsync: updateProfile, isPending } = useUpdateProfileMutation()
const { mutateAsync: sendTestEmail, isPending: isSendingTest } = useSendTestEmailMutation()

const DIGEST_OPTIONS = [
  { label: 'Off', value: 'off', description: 'No email digest', icon: 'i-lucide-bell-off' },
  { label: 'Daily', value: 'daily', description: 'Every day at 9:00 AM UTC', icon: 'i-lucide-calendar-clock' },
  { label: 'Weekly', value: 'weekly', description: 'Every Monday at 9:00 AM UTC', icon: 'i-lucide-calendar-range' }
]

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
  <UDashboardPanel id="notifications-settings">
    <template #header>
      <UDashboardNavbar title="Notifications">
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
      <div class="max-w-2xl space-y-6">
        <!-- Loading -->
        <template v-if="isLoading">
          <USkeleton class="h-20 rounded-xl" />
          <USkeleton class="h-40 rounded-xl" />
        </template>

        <template v-else-if="user">
          <!-- Global Email Toggle -->
          <section class="space-y-3">
            <div class="px-1">
              <h2 class="text-sm font-semibold">
                Email Notifications
              </h2>
              <p class="text-xs text-muted mt-0.5">
                Control whether you receive email notifications globally
              </p>
            </div>

            <div class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden">
              <div class="flex items-center justify-between gap-4 px-5 py-4">
                <div class="flex items-center gap-3.5">
                  <div class="flex items-center justify-center size-10 rounded-xl bg-primary-100 dark:bg-primary-900/30 shrink-0">
                    <UIcon
                      name="i-lucide-mail"
                      class="size-5 text-primary"
                    />
                  </div>
                  <div>
                    <p class="text-sm font-medium">
                      Email notifications
                    </p>
                    <p class="text-xs text-muted mt-0.5">
                      Receive email alerts when agent runs complete, fail, or time out
                    </p>
                  </div>
                </div>
                <USwitch
                  :model-value="user.email_notifications"
                  :loading="isPending"
                  @update:model-value="toggleEmailNotifications"
                />
              </div>

              <div
                v-if="!user.email_notifications"
                class="flex items-center gap-2.5 px-5 py-3 bg-amber-50/50 dark:bg-amber-950/20"
              >
                <UIcon
                  name="i-lucide-info"
                  class="size-4 text-amber-500 shrink-0"
                />
                <p class="text-xs text-muted">
                  Email notifications are disabled globally. Per-agent email settings will be ignored until you enable this.
                </p>
              </div>
            </div>
          </section>

          <!-- Email Digest -->
          <section class="space-y-3">
            <div class="px-1">
              <h2 class="text-sm font-semibold">
                Email Digest
              </h2>
              <p class="text-xs text-muted mt-0.5">
                Receive a periodic summary of your agent run activity
              </p>
            </div>

            <div class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden">
              <button
                v-for="option in DIGEST_OPTIONS"
                :key="option.value"
                type="button"
                class="flex items-center justify-between gap-4 px-5 py-4 w-full text-left transition-colors hover:bg-muted/30"
                :class="{ 'bg-primary-50/50 dark:bg-primary-950/20': user.email_digest === option.value }"
                :disabled="isPending || !user.email_notifications"
                @click="user.email_digest !== option.value && updateDigest(option.value)"
              >
                <div class="flex items-center gap-3.5">
                  <div
                    class="flex items-center justify-center size-10 rounded-xl shrink-0"
                    :class="user.email_digest === option.value
                      ? 'bg-primary-100 dark:bg-primary-900/30'
                      : 'bg-muted/50'"
                  >
                    <UIcon
                      :name="option.icon"
                      class="size-5"
                      :class="user.email_digest === option.value ? 'text-primary' : 'text-muted'"
                    />
                  </div>
                  <div>
                    <p class="text-sm font-medium">
                      {{ option.label }}
                    </p>
                    <p class="text-xs text-muted mt-0.5">
                      {{ option.description }}
                    </p>
                  </div>
                </div>
                <div
                  class="size-5 rounded-full border-2 shrink-0 flex items-center justify-center transition-colors"
                  :class="user.email_digest === option.value
                    ? 'border-primary bg-primary'
                    : 'border-muted'"
                >
                  <div
                    v-if="user.email_digest === option.value"
                    class="size-2 rounded-full bg-white"
                  />
                </div>
              </button>
            </div>

            <p
              v-if="!user.email_notifications"
              class="text-xs text-muted px-1"
            >
              Enable email notifications above to use email digests.
            </p>
          </section>

          <!-- Send Test Email -->
          <section class="space-y-3">
            <div class="px-1">
              <h2 class="text-sm font-semibold">
                Test Email
              </h2>
              <p class="text-xs text-muted mt-0.5">
                Verify that email delivery is working for your account
              </p>
            </div>

            <div class="rounded-xl border border-default bg-default overflow-hidden">
              <div class="flex items-center justify-between gap-4 px-5 py-4">
                <div class="flex items-center gap-3.5">
                  <div class="flex items-center justify-center size-10 rounded-xl bg-muted/50 shrink-0">
                    <UIcon
                      name="i-lucide-send"
                      class="size-5 text-muted"
                    />
                  </div>
                  <div>
                    <p class="text-sm font-medium">
                      Send test email
                    </p>
                    <p class="text-xs text-muted mt-0.5">
                      Send a test email to <span class="font-medium">{{ user.email }}</span>
                    </p>
                  </div>
                </div>
                <UButton
                  label="Send"
                  icon="i-lucide-send"
                  size="sm"
                  variant="soft"
                  :loading="isSendingTest"
                  :disabled="!user.email_notifications"
                  @click="handleSendTestEmail"
                />
              </div>
            </div>
          </section>

          <!-- Per-Agent Settings Info -->
          <section class="space-y-3">
            <div class="px-1">
              <h2 class="text-sm font-semibold">
                Per-Agent Settings
              </h2>
              <p class="text-xs text-muted mt-0.5">
                Fine-tune notification preferences for each agent individually
              </p>
            </div>

            <div class="rounded-xl border border-default bg-default p-5">
              <div class="flex items-start gap-3.5">
                <div class="flex items-center justify-center size-10 rounded-xl bg-muted/50 shrink-0">
                  <UIcon
                    name="i-lucide-settings-2"
                    class="size-5 text-muted"
                  />
                </div>
                <div class="flex-1 min-w-0">
                  <p class="text-sm font-medium">
                    Agent-level notification settings
                  </p>
                  <p class="text-xs text-muted mt-1 leading-relaxed">
                    You can configure which events trigger notifications (success, failure, timeout) and which channels to use (in-app, email) for each agent individually. Go to any agent's detail page and open the <strong>Notifications</strong> tab.
                  </p>
                  <UButton
                    to="/agents"
                    label="Go to Agents"
                    icon="i-lucide-arrow-right"
                    variant="soft"
                    color="neutral"
                    size="xs"
                    class="mt-3"
                  />
                </div>
              </div>
            </div>
          </section>

          <!-- Notification History -->
          <section class="space-y-3">
            <div class="px-1">
              <h2 class="text-sm font-semibold">
                Notification History
              </h2>
              <p class="text-xs text-muted mt-0.5">
                View past notifications and unread alerts
              </p>
            </div>

            <div class="rounded-xl border border-default bg-default overflow-hidden">
              <NuxtLink
                to="/notifications"
                class="group flex items-center gap-3.5 px-5 py-4 transition-colors hover:bg-muted/30"
              >
                <div class="flex items-center justify-center size-10 rounded-xl bg-muted/50 shrink-0">
                  <UIcon
                    name="i-lucide-bell"
                    class="size-5 text-muted"
                  />
                </div>
                <div class="flex-1 min-w-0">
                  <p class="text-sm font-medium">
                    View all notifications
                  </p>
                  <p class="text-xs text-muted mt-0.5">
                    Browse your notification history, mark as read, and manage alerts
                  </p>
                </div>
                <UIcon
                  name="i-lucide-chevron-right"
                  class="size-4 text-muted shrink-0 transition-transform group-hover:translate-x-0.5"
                />
              </NuxtLink>
            </div>
          </section>
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
