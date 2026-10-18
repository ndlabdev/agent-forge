<script setup lang="ts">
import { inviteMemberSchema, type InviteMemberForm } from '~/validations/org'
import type { OrgRole } from '~/types/role'
import { useInviteMemberMutation } from '~/queries/useOrg'
import { ASSIGNABLE_ROLES, ROLE_LABELS, ROLE_RANK } from '~/utils/constants'
import { getErrorMessage } from '~/utils/error'

const toast = useToast()
const { mutateAsync, isPending } = useInviteMemberMutation()
const { role: myRole } = useOrgRole()

const state = reactive<InviteMemberForm>({
  email: ''
})
const role = ref<OrgRole>('member')
// Only to a role below your own (backend core/permissions): an admin invites members and viewers.
const roleOptions = computed(() => ASSIGNABLE_ROLES
  .filter(r => ROLE_RANK[r] < (ROLE_RANK[(myRole.value ?? 'viewer') as OrgRole] ?? 0))
  .map(r => ({ value: r, label: ROLE_LABELS[r] })))

async function onSubmit() {
  try {
    await mutateAsync({ email: state.email, role: role.value })
    toast.add({ title: 'Invitation sent', description: `Invited ${state.email} as ${ROLE_LABELS[role.value]}`, color: 'success' })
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
    <USelect
      v-model="role"
      :items="roleOptions"
      class="w-28 shrink-0"
      aria-label="Role"
    />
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
