<script setup lang="ts">
import { useSubscriptionQuery, usePortalMutation } from '~/queries/useBilling'

const props = defineProps<{
  tier: string
}>()

const { data: subData } = useSubscriptionQuery()
const { mutate: openPortal, isPending: isPortalLoading } = usePortalMutation()
const toast = useToast()

const subscription = computed(() => subData.value?.data)
const hasActiveSubscription = computed(() => subscription.value?.status === 'active')

const TIER_MAP = Object.freeze({
  free: { label: 'Free', icon: 'i-lucide-circle-user', color: 'neutral' as const, desc: 'Upgrade to unlock more models & features' },
  pro: { label: 'Pro', icon: 'i-lucide-crown', color: 'primary' as const, desc: '600 credits/month included' },
  business: { label: 'Business', icon: 'i-lucide-gem', color: 'info' as const, desc: '1,800 credits/month included' }
})

type TierKey = keyof typeof TIER_MAP
const plan = computed(() => TIER_MAP[props.tier as TierKey] ?? TIER_MAP.free)

const renewalDate = computed(() => {
  if (!subscription.value?.current_period_end) return null
  return new Date(subscription.value.current_period_end).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric'
  })
})

const STATUS_MAP = Object.freeze({
  active: { label: 'Active', color: 'success' as const },
  past_due: { label: 'Past Due', color: 'warning' as const },
  canceled: { label: 'Canceled', color: 'error' as const },
  trialing: { label: 'Trial', color: 'info' as const }
})

type StatusKey = keyof typeof STATUS_MAP
const statusBadge = computed(() => {
  const s = subscription.value?.status as StatusKey
  return STATUS_MAP[s] ?? null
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
