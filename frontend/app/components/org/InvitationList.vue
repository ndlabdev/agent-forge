<script setup lang="ts">
import type { InvitationSent, OrgInvitationOut } from '~/types/org'
import type { OrgRole } from '~/types/role'
import { useResendInvitationMutation, useRevokeInvitationMutation } from '~/queries/useOrg'
import { ROLE_LABELS, ROLE_RANK } from '~/utils/constants'
import { getErrorMessage } from '~/utils/error'

defineProps<{
  invitations: OrgInvitationOut[]
  loading: boolean
}>()

const toast = useToast()
const { role: myRole } = useOrgRole()
const { mutateAsync: resend, isPending: resending } = useResendInvitationMutation()
const { mutateAsync: revoke } = useRevokeInvitationMutation()
// The new link of one sent again: shown this once.
const sent = ref<InvitationSent | null>(null)

// Only below your own role (backend core/permissions): an admin doesn't change an invitation as admin.
function canActOn(role: string) {
  return (ROLE_RANK[(myRole.value ?? 'viewer') as OrgRole] ?? 0) > (ROLE_RANK[role as OrgRole] ?? 99)
}

async function onResend(inv: OrgInvitationOut) {
  try {
    sent.value = (await resend(inv.id)).data
    toast.add({ title: sent.value.emailed ? 'Sent again' : 'New link made', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Could not send it again', description: getErrorMessage(err), color: 'error' })
  }
}

async function onRevoke(inv: OrgInvitationOut) {
  try {
    await revoke(inv.id)
    if (sent.value?.id === inv.id) sent.value = null
    toast.add({ title: `Invitation to ${inv.email} taken back`, color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Could not take it back', description: getErrorMessage(err), color: 'error' })
  }
}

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
          {{ ROLE_LABELS[inv.role as keyof typeof ROLE_LABELS] ?? inv.role }}
          · {{ daysUntilExpiry(inv.expires_at) }}<template v-if="inv.invited_by_name">
            · by {{ inv.invited_by_name }}
          </template>
        </p>
      </div>
      <template v-if="canActOn(inv.role)">
        <UTooltip text="Send again (a new link)">
          <UButton
            icon="i-lucide-refresh-cw"
            color="neutral"
            variant="ghost"
            size="xs"
            :loading="resending"
            :aria-label="`Send the invitation to ${inv.email} again`"
            @click="onResend(inv)"
          />
        </UTooltip>
        <UTooltip text="Take back">
          <UButton
            icon="i-lucide-x"
            color="error"
            variant="ghost"
            size="xs"
            :aria-label="`Take back the invitation to ${inv.email}`"
            @click="onRevoke(inv)"
          />
        </UTooltip>
      </template>
      <UBadge
        v-else
        :color="isExpiringSoon(inv.expires_at) ? 'warning' : 'info'"
        variant="subtle"
        size="sm"
        class="shrink-0"
      >
        pending
      </UBadge>
    </div>
  </div>
  <OrgInvitationLink
    v-if="sent"
    :sent="sent"
    class="mt-3"
    @close="sent = null"
  />
</template>
