<script setup lang="ts">
import { inviteMemberSchema, type InviteMemberForm } from '~/validations/org'
import { useInviteMemberMutation } from '~/queries/useOrg'
import { getErrorMessage } from '~/utils/error'

const toast = useToast()
const { mutateAsync, isPending } = useInviteMemberMutation()

const state = reactive<InviteMemberForm>({
  email: ''
})

async function onSubmit() {
  try {
    await mutateAsync(state.email)
    toast.add({ title: 'Invitation sent', description: `Invited ${state.email}`, color: 'success' })
    state.email = ''
  } catch (err: unknown) {
    toast.add({ title: 'Failed to send invitation', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <UForm
    :schema="inviteMemberSchema"
    :state="state"
    class="flex items-start gap-2"
    @submit="onSubmit"
  >
    <UFormField
      name="email"
      class="flex-1"
    >
      <UInput
        v-model="state.email"
        type="email"
        placeholder="colleague@company.com"
        icon="i-lucide-mail"
        class="w-full"
      />
    </UFormField>
    <UButton
      type="submit"
      label="Send Invite"
      icon="i-lucide-send"
      :loading="isPending"
      class="shrink-0"
      size="md"
    />
  </UForm>
</template>
