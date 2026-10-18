<script setup lang="ts">
import type { InvitationSent } from '~/types/org'
import { ROLE_LABELS } from '~/utils/constants'

// The link of an invitation just made or sent again — shown this once (only
// a hash of it is kept), with whether it went out by email.
const props = defineProps<{ sent: InvitationSent }>()
defineEmits<{ close: [] }>()

const toast = useToast()
const role = computed(() => ROLE_LABELS[props.sent.role as keyof typeof ROLE_LABELS] ?? props.sent.role)

async function copy() {
  try {
    await navigator.clipboard.writeText(props.sent.link)
    toast.add({ title: 'Link copied', color: 'success' })
  } catch {
    toast.add({ title: 'Could not copy — select the link and copy it', color: 'warning' })
  }
}
</script>

<template>
  <div
    class="rounded-xl border border-default bg-muted/20 p-3 space-y-2"
    data-testid="invitation-link"
  >
    <div class="flex items-start gap-2">
      <UIcon
        :name="sent.emailed ? 'i-lucide-mail-check' : 'i-lucide-link'"
        class="size-4 mt-0.5 shrink-0"
        :class="sent.emailed ? 'text-emerald-500' : 'text-amber-500'"
      />
      <p class="text-xs flex-1">
        <template v-if="sent.emailed">
          Emailed to <span class="font-medium">{{ sent.email }}</span> as {{ role }}. You can also send them this link:
        </template>
        <template v-else>
          Email isn't set up, so nothing was sent: send <span class="font-medium">{{ sent.email }}</span> this link yourself.
          They join as {{ role }} by signing in with that address.
        </template>
      </p>
      <UButton
        icon="i-lucide-x"
        color="neutral"
        variant="ghost"
        size="xs"
        aria-label="Close"
        @click="$emit('close')"
      />
    </div>
    <div class="flex items-center gap-2">
      <UInput
        :model-value="sent.link"
        readonly
        size="xs"
        class="flex-1 font-mono"
        aria-label="Invitation link"
        @focus="($event.target as HTMLInputElement).select()"
      />
      <UButton
        icon="i-lucide-copy"
        label="Copy"
        size="xs"
        @click="copy"
      />
    </div>
    <p class="text-[11px] text-muted">
      Shown only now. It works for 7 days; "Send again" makes a new one.
    </p>
  </div>
</template>
