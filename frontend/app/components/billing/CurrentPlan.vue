<script setup lang="ts">
import { useSubscriptionQuery, usePortalMutation } from '~/queries/useBilling'
import { getTier, TIER_CREDITS } from '~/utils/constants'

const props = defineProps<{
  tier: string
}>()

const { data: subData } = useSubscriptionQuery()
const { mutate: openPortal, isPending: isPortalLoading } = usePortalMutation()
const toast = useToast()

const subscription = computed(() => subData.value?.data)
const hasActiveSubscription = computed(() => subscription.value?.status === 'active')

// Pulls the credit count from the single source of truth (TIER_CREDITS in
// constants.ts) so a future allowance change is one edit.
const TIER_DESC: Record<string, string> = {
  free: 'Upgrade to unlock more models & features',
  pro: `${TIER_CREDITS.pro.toLocaleString()} credits/month included`,
  business: `${TIER_CREDITS.business.toLocaleString()} credits/month included`
}

const plan = computed(() => ({
  ...getTier(props.tier),
  desc: TIER_DESC[props.tier] ?? TIER_DESC.free
}))

const renewalDate = computed(() => {
  if (!subscription.value?.current_period_end) return null
  return new Date(subscription.value.current_period_end).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric'
  })
})

const STATUS_MAP: Record<string, { label: string, color: 'success' | 'warning' | 'error' | 'info' }> = {
  active: { label: 'Active', color: 'success' },
  past_due: { label: 'Past Due', color: 'warning' },
  canceled: { label: 'Canceled', color: 'error' },
  trialing: { label: 'Trial', color: 'info' }
}

const statusBadge = computed(() => {
  const status = subscription.value?.status
  return status ? STATUS_MAP[status] ?? null : null
})

function handleManage() {
  openPortal(undefined, {
    onSuccess: (res) => {
      if (res.data?.url) {
        window.location.href = res.data.url
      }
    },
    onError: (err: unknown) => {
      toast.add({ title: 'Failed to open billing portal', description: getErrorMessage(err, 'Please try again.'), color: 'error' })
    }
  })
}
</script>

<template>
  <div class="rounded-xl border border-default bg-default px-5 py-4">
    <div class="flex items-center justify-between mb-3">
      <span class="text-xs font-medium text-muted uppercase tracking-wider">Current Plan</span>
      <UBadge
        v-if="statusBadge"
        :color="statusBadge.color"
        variant="subtle"
        size="xs"
      >
        {{ statusBadge.label }}
      </UBadge>
      <UBadge
        v-else-if="tier === 'free'"
        color="neutral"
        variant="subtle"
        size="xs"
      >
        Free Tier
      </UBadge>
    </div>

    <div class="flex items-center gap-3">
      <div class="flex items-center justify-center size-10 rounded-lg bg-primary-100 dark:bg-primary-900/30 shrink-0">
        <UIcon
          :name="plan.icon"
          class="size-5 text-primary-600 dark:text-primary-400"
        />
      </div>
      <div class="flex-1 min-w-0">
        <span class="text-2xl font-bold tracking-tight">{{ plan.label }}</span>
        <p class="text-xs text-muted mt-0.5">
          {{ subscription?.cancel_at_period_end && renewalDate
            ? `Cancels on ${renewalDate}`
            : renewalDate
              ? `Renews ${renewalDate}`
              : plan.desc
          }}
        </p>
      </div>
    </div>

    <!-- Manage subscription -->
    <UButton
      v-if="hasActiveSubscription"
      block
      color="neutral"
      variant="outline"
      size="xs"
      class="mt-4"
      :loading="isPortalLoading"
      @click="handleManage"
    >
      <template #leading>
        <UIcon
          name="i-lucide-settings"
          class="size-3.5"
        />
      </template>
      Manage Subscription
    </UButton>
  </div>
</template>
