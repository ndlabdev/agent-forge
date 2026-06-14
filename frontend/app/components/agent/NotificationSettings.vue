<script setup lang="ts">
import {
  useNotificationSettingsQuery,
  useUpdateNotificationSettingsMutation
} from '~/queries/useNotifications'

const props = defineProps<{ agentId: string }>()
const toast = useToast()

const { data, isLoading } = useNotificationSettingsQuery(() => props.agentId)
const updateMutation = useUpdateNotificationSettingsMutation(() => props.agentId)

const settings = computed(() => data.value?.data)

async function toggle(field: string, value: boolean | string) {
  if (!settings.value) return
  try {
    await updateMutation.mutateAsync({
      on_success: settings.value.on_success,
      on_failure: settings.value.on_failure,
      on_timeout: settings.value.on_timeout,
      channel_in_app: settings.value.channel_in_app,
      channel_email: settings.value.channel_email,
      channel_push: settings.value.channel_push,
      [field]: Boolean(value)
    })
  } catch {
    toast.add({ title: 'Failed to update notification settings', color: 'error' })
  }
}
</script>

<template>
  <div class="space-y-4 pb-2">
    <div
      v-if="isLoading"
      class="space-y-3"
    >
      <USkeleton class="h-6 w-48 rounded" />
      <USkeleton class="h-6 w-48 rounded" />
    </div>

    <template v-else-if="settings">
      <!-- Events -->
      <div class="space-y-2">
        <p class="text-sm font-medium text-muted">
          Notify me when a run...
        </p>
        <div class="flex flex-col gap-2">
          <UCheckbox
            :model-value="settings.on_success"
            label="Completes successfully"
            @update:model-value="toggle('on_success', $event)"
          />
          <UCheckbox
            :model-value="settings.on_failure"
            label="Fails with an error"
            @update:model-value="toggle('on_failure', $event)"
          />
          <UCheckbox
            :model-value="settings.on_timeout"
            label="Times out"
            @update:model-value="toggle('on_timeout', $event)"
          />
        </div>
      </div>

      <!-- Channels -->
      <div class="space-y-2">
        <p class="text-sm font-medium text-muted">
          Notification channels
        </p>
        <div class="flex flex-col gap-2">
          <UCheckbox
            :model-value="settings.channel_in_app"
            label="In-app notifications"
            @update:model-value="toggle('channel_in_app', $event)"
          />
          <UCheckbox
            :model-value="settings.channel_email"
            label="Email notifications"
            @update:model-value="toggle('channel_email', $event)"
          />
          <UCheckbox
            :model-value="settings.channel_push"
            label="Browser push notifications"
            @update:model-value="toggle('channel_push', $event)"
          />
        </div>
      </div>
    </template>
  </div>
</template>
