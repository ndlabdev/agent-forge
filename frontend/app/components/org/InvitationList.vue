<script setup lang="ts">
import type { OrgInvitationOut } from '~/types/org'

defineProps<{
  invitations: OrgInvitationOut[]
  loading: boolean
}>()

function daysUntilExpiry(expiresAt: string) {
  const diff = new Date(expiresAt).getTime() - Date.now()
  const days = Math.ceil(diff / (1000 * 60 * 60 * 24))
  if (days <= 0) return 'Expired'
  if (days === 1) return '1 day left'
  return `${days} days left`
}

function isExpiringSoon(expiresAt: string) {
  const diff = new Date(expiresAt).getTime() - Date.now()
  return diff < 2 * 24 * 60 * 60 * 1000
}
</script>

<template>
  <!-- Loading -->
  <div
    v-if="loading"
    class="space-y-3"
  >
    <USkeleton
      v-for="i in 2"
      :key="i"
      class="h-14 rounded-xl"
    />
  </div>

  <!-- Empty -->
  <div
    v-else-if="invitations.length === 0"
    class="rounded-xl border border-dashed border-default p-6 text-center"
  >
    <UIcon
      name="i-lucide-mail-plus"
      class="size-6 text-muted mx-auto"
    />
    <p class="text-xs text-muted mt-2">
      No pending invitations
    </p>
  </div>

  <!-- Invitations -->
  <div
    v-else
    class="rounded-xl border border-default bg-default overflow-hidden"
  >
    <div
      v-for="(inv, index) in invitations"
      :key="inv.id"
      class="flex items-center gap-3 px-4 py-3.5 sm:px-5"
      :class="index !== invitations.length - 1 && 'border-b border-default'"
    >
      <div
        class="flex items-center justify-center size-10 rounded-full shrink-0"
        :class="isExpiringSoon(inv.expires_at)
          ? 'bg-amber-100 dark:bg-amber-900/30'
          : 'bg-blue-100 dark:bg-blue-900/30'"
      >
        <UIcon
          name="i-lucide-send"
          class="size-4"
          :class="isExpiringSoon(inv.expires_at)
            ? 'text-amber-500'
            : 'text-blue-500'"
        />
      </div>
      <div class="flex-1 min-w-0">
        <p class="text-sm font-medium truncate">
          {{ inv.email }}
        </p>
        <p class="text-xs text-muted mt-0.5">
          {{ daysUntilExpiry(inv.expires_at) }}
        </p>
      </div>
      <UBadge
        :color="isExpiringSoon(inv.expires_at) ? 'warning' : 'info'"
        variant="subtle"
        size="xs"
        class="shrink-0"
      >
        pending
      </UBadge>
    </div>
  </div>
</template>
