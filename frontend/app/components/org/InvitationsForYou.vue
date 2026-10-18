<script setup lang="ts">
import type { InvitationForYou } from '~/types/org'
import { useAcceptMyInvitationMutation, useDeclineMyInvitationMutation, useMyInvitationsQuery } from '~/queries/useOrg'
import { ROLE_LABELS } from '~/utils/constants'
import { formatShortDate } from '~/utils/formatters'
import { getErrorMessage } from '~/utils/error'

// Invitations to your email address (once it is verified), whichever
// organization you are in — accept or decline them here. Nothing shows when there are none.
const toast = useToast()
const { data } = useMyInvitationsQuery()
const invitations = computed(() => data.value?.data ?? [])
const { mutateAsync: accept, isPending: accepting } = useAcceptMyInvitationMutation()
const { mutateAsync: decline } = useDeclineMyInvitationMutation()

async function onAccept(inv: InvitationForYou) {
  try {
    await accept(inv.id)
    toast.add({ title: `You joined ${inv.org_name}`, description: 'It is now the organization selected.', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Could not accept', description: getErrorMessage(err), color: 'error' })
  }
}

async function onDecline(inv: InvitationForYou) {
  try {
    await decline(inv.id)
    toast.add({ title: `Invitation to ${inv.org_name} declined`, color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Could not decline', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <div
    v-if="invitations.length"
    class="space-y-2"
    data-testid="invitations-for-you"
  >
    <h2 class="text-xs font-semibold uppercase tracking-wider text-muted px-1">
      Invitations for you
    </h2>
    <div class="rounded-xl border border-primary/30 bg-primary/5 divide-y divide-default overflow-hidden">
      <div
        v-for="inv in invitations"
        :key="inv.id"
        class="flex flex-wrap items-center gap-3 px-4 py-3"
      >
        <UIcon
          name="i-lucide-mail-open"
          class="size-4 text-primary shrink-0"
        />
        <div class="flex-1 min-w-0">
          <p class="text-sm font-medium truncate">
            {{ inv.org_name }}
          </p>
          <p class="text-xs text-muted">
            As {{ ROLE_LABELS[inv.role as keyof typeof ROLE_LABELS] ?? inv.role }}<template v-if="inv.invited_by_name">
              · invited by {{ inv.invited_by_name }}
            </template>
            · until {{ formatShortDate(inv.expires_at) }}
          </p>
        </div>
        <UButton
          label="Decline"
          color="neutral"
          variant="ghost"
          size="xs"
          @click="onDecline(inv)"
        />
        <UButton
          label="Accept"
          icon="i-lucide-check"
          size="xs"
          :loading="accepting"
          @click="onAccept(inv)"
        />
      </div>
    </div>
  </div>
</template>
