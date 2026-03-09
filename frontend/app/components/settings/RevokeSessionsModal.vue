<script setup lang="ts">
import { useRevokeSessionsMutation } from '~/queries/useUser'

const open = defineModel<boolean>('open', { default: false })

const { mutate: revokeSessions, isPending } = useRevokeSessionsMutation()
const toast = useToast()

function handleConfirm() {
  revokeSessions(undefined, {
    onError: () => {
      toast.add({ title: 'Failed to revoke sessions', color: 'error' })
    }
  })
}
</script>

<template>
  <UModal
    v-model:open="open"
    title="Sign out everywhere"
    description="Are you sure you want to revoke all active sessions? You will be signed out and need to log in again."
    :ui="{ footer: 'justify-end' }"
  >
    <template #footer>
      <UButton
        label="Cancel"
        color="neutral"
        variant="outline"
        @click="open = false"
      />
      <UButton
        label="Sign out all sessions"
        color="error"
        variant="soft"
        :loading="isPending"
        @click="handleConfirm"
      />
    </template>
  </UModal>
</template>
