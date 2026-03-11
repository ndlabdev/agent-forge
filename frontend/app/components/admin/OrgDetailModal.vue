<script setup lang="ts">
import { useAdminOrgDetailQuery } from '~/queries/useAdmin'

const props = defineProps<{
  open: boolean
  orgId: string | null
}>()

defineEmits<{
  close: []
}>()

const { data, isLoading } = useAdminOrgDetailQuery(
  computed(() => props.orgId ?? '')
)
const org = computed(() => data.value?.data)

const SUBSCRIPTION_LABELS: Record<string, string> = {
  active: 'Active',
  past_due: 'Past Due',
  canceled: 'Canceled',
  trialing: 'Trialing',
  incomplete: 'Incomplete'
}

const infoItems = computed(() => {
  if (!org.value) return []
  return [
    { label: 'Organization ID', value: org.value.id },
    { label: 'Slug', value: org.value.slug },
    { label: 'Tier', value: org.value.tier.charAt(0).toUpperCase() + org.value.tier.slice(1) },
    { label: 'Status', value: org.value.is_active ? 'Active' : 'Inactive' },
    { label: 'Credits', value: formatNumber(org.value.credits) },
    { label: 'Members', value: String(org.value.member_count) },
    { label: 'Owner', value: org.value.owner_email || '—' },
    { label: 'Owner ID', value: org.value.owner_id },
    { label: 'Subscription', value: org.value.subscription_status ? (SUBSCRIPTION_LABELS[org.value.subscription_status] || org.value.subscription_status) : '—' },
    { label: 'Stripe Customer', value: org.value.stripe_customer_id || '—' },
    { label: 'Created', value: formatDateTimeFull(org.value.created_at) },
    { label: 'Updated', value: org.value.updated_at ? formatDateTimeFull(org.value.updated_at) : '—' }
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
          {{ org?.name || 'Organization Details' }}
        </h3>
        <UBadge
          v-if="org"
          :color="org.is_active ? 'success' : 'error'"
          variant="subtle"
          size="xs"
        >
          {{ org.is_active ? 'Active' : 'Inactive' }}
        </UBadge>
        <UBadge
          v-if="org"
          color="neutral"
          variant="subtle"
          size="xs"
          class="capitalize"
        >
          {{ org.tier }}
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
        v-else-if="org"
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
