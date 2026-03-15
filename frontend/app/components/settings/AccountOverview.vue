<script setup lang="ts">
import type { UserOut } from '~/types/user'
import { getTier, OAUTH_PROVIDER_LABELS } from '~/utils/constants'

const props = defineProps<{
  user: UserOut
  credits: number
}>()

const tier = computed(() => getTier(props.user.tier))

const memberSince = computed(() =>
  new Date(props.user.created_at).toLocaleDateString('en-US', { month: 'long', year: 'numeric' })
)

const loginMethods = computed(() => {
  const methods: string[] = []
  if (props.user.has_password) methods.push('Email & Password')
  for (const p of props.user.oauth_providers ?? []) {
    methods.push(OAUTH_PROVIDER_LABELS[p] ?? p)
  }
  return methods.length ? methods.join(', ') : 'Email & Password'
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
      <span class="text-sm">{{ loginMethods }}</span>
    </div>
    <div class="flex items-center justify-between px-4 py-3">
      <span class="text-sm text-muted">Joined</span>
      <span class="text-sm text-muted">{{ memberSince }}</span>
    </div>
  </div>
</template>
