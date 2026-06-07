<script setup lang="ts">
import { useAdminUserDetailQuery } from '~/queries/useAdmin'

const props = defineProps<{
  open: boolean
  userId: string | null
}>()

defineEmits<{
  close: []
}>()

const { data, isLoading } = useAdminUserDetailQuery(
  computed(() => props.userId ?? '')
)
const user = computed(() => data.value?.data)

const infoItems = computed(() => {
  if (!user.value) return []
  return [
    { label: 'Email', value: user.value.email },
    { label: 'Name', value: user.value.name || '-' },
    { label: 'Tier', value: user.value.tier },
    { label: 'Credits', value: formatNumber(user.value.credits) },
    { label: 'Status', value: user.value.is_active ? 'Active' : 'Disabled' },
    { label: 'Admin', value: user.value.is_admin ? 'Yes' : 'No' },
    { label: 'Verified', value: user.value.is_verified ? 'Yes' : 'No' },
    { label: 'Auth', value: user.value.oauth_providers?.length ? user.value.oauth_providers.join(', ') : 'Password' },
    { label: 'Email Notifications', value: user.value.email_notifications ? 'Enabled' : 'Disabled' },
    { label: 'Email Digest', value: user.value.email_digest },
    { label: 'Analytics Report', value: user.value.email_report_frequency || 'off' },
    { label: 'Subscription', value: user.value.subscription_status || 'None' },
    { label: 'Total Agents', value: formatNumber(user.value.total_agents) },
    { label: 'Total Runs', value: formatNumber(user.value.total_runs) },
    { label: 'Created', value: formatDateTimeFull(user.value.created_at) },
    { label: 'Last Login', value: user.value.last_login_at ? formatDateTimeFull(user.value.last_login_at) : 'Never' }
  ]
})
</script>

<template>
  <UModal
    :open="open"
    @close="$emit('close')"
  >
    <template #header>
      <div class="flex items-center gap-2">
        <h3 class="text-base font-semibold truncate">
          {{ user?.name || user?.email || 'User Details' }}
        </h3>
        <UBadge
          v-if="user"
          :color="user.is_active ? 'success' : 'error'"
          variant="subtle"
          size="xs"
        >
          {{ user.is_active ? 'Active' : 'Disabled' }}
        </UBadge>
        <UBadge
          v-if="user"
          color="info"
          variant="subtle"
          size="xs"
        >
          {{ user.tier }}
        </UBadge>
      </div>
    </template>

    <template #body>
      <div
        v-if="isLoading"
        class="space-y-3"
      >
        <USkeleton
          v-for="i in 6"
          :key="i"
          class="h-5 rounded"
        />
      </div>

      <div
        v-else-if="user"
        class="space-y-4"
      >
        <!-- Info grid -->
        <div class="grid grid-cols-2 gap-x-4 gap-y-2">
          <div
            v-for="item in infoItems"
            :key="item.label"
          >
            <p class="text-xs text-muted">
              {{ item.label }}
            </p>
            <p class="text-sm font-medium truncate">
              {{ item.value }}
            </p>
          </div>
        </div>
      </div>
    </template>

    <template #footer>
      <div class="flex justify-end">
        <UButton
          color="neutral"
          variant="outline"
          @click="$emit('close')"
        >
          Close
        </UButton>
      </div>
    </template>
  </UModal>
</template>
