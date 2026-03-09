<script setup lang="ts">
import type { UserOut } from '~/types/user'

const props = defineProps<{
  user: UserOut
  credits: number
}>()

const TIER_MAP = Object.freeze({
  free: { label: 'Free', color: 'neutral' as const },
  pro: { label: 'Pro', color: 'primary' as const },
  business: { label: 'Business', color: 'info' as const }
})

type TierKey = keyof typeof TIER_MAP
const tier = computed(() => TIER_MAP[(props.user.tier as TierKey) ?? 'free'] ?? TIER_MAP.free)

const memberSince = computed(() =>
  new Date(props.user.created_at).toLocaleDateString('en-US', { month: 'long', year: 'numeric' })
)

const loginMethod = computed(() => {
  if (props.user.oauth_provider === 'google') return 'Google'
  if (props.user.oauth_provider === 'github') return 'GitHub'
  return 'Email & Password'
})
</script>

<template>
  <div class="rounded-xl border border-default bg-default divide-y divide-default">
    <div class="flex items-center justify-between px-4 py-3">
      <span class="text-sm text-muted">Plan</span>
      <UBadge
        :color="tier.color"
        variant="subtle"
        size="xs"
        class="capitalize"
      >
        {{ tier.label }}
      </UBadge>
    </div>
    <div class="flex items-center justify-between px-4 py-3">
      <span class="text-sm text-muted">Credits</span>
      <span class="text-sm font-semibold tabular-nums">{{ formatNumber(credits) }}</span>
    </div>
    <div class="flex items-center justify-between px-4 py-3">
      <span class="text-sm text-muted">Status</span>
      <UBadge
        :color="user.is_verified ? 'success' : 'warning'"
        variant="subtle"
        size="xs"
      >
        {{ user.is_verified ? 'Verified' : 'Unverified' }}
      </UBadge>
    </div>
    <div class="flex items-center justify-between px-4 py-3">
      <span class="text-sm text-muted">Login method</span>
      <span class="text-sm">{{ loginMethod }}</span>
    </div>
    <div class="flex items-center justify-between px-4 py-3">
      <span class="text-sm text-muted">Joined</span>
      <span class="text-sm text-muted">{{ memberSince }}</span>
    </div>
  </div>
</template>
