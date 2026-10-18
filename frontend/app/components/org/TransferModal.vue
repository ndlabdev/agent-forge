<script setup lang="ts">
import type { OrgMemberOut, OrgOut } from '~/types/org'
import { useTransferOwnershipMutation } from '~/queries/useOrg'
import { useUserQuery } from '~/queries/useUser'
import { getErrorMessage } from '~/utils/error'

// Hand the organization over to one of its admins (backend orgs.transfer_ownership):
// they become its owner — its billing, its deletion — and you stay, as an admin.
const props = defineProps<{
  org: OrgOut
  members: OrgMemberOut[]
}>()
const open = defineModel<boolean>('open', { default: false })

const toast = useToast()
const { data: userData } = useUserQuery()
const hasPassword = computed(() => !!userData.value?.data?.has_password)
const { mutateAsync, isPending } = useTransferOwnershipMutation()

const admins = computed(() => props.members
  .filter(m => m.role === 'admin')
  .map(m => ({ value: m.user_id, label: m.name || m.email || 'An admin' })))
const to = ref<string | undefined>()
const confirmation = ref('')
const password = ref('')
const ready = computed(() => !!to.value && confirmation.value.trim() === props.org.name && (!hasPassword.value || !!password.value))

watch(open, (isOpen) => {
  if (!isOpen) {
    to.value = undefined
    confirmation.value = ''
    password.value = ''
  }
})

async function onConfirm() {
  if (!to.value) return
  try {
    const res = await mutateAsync({ userId: to.value, confirmation: confirmation.value, password: password.value || null })
    toast.add({ title: res.message, description: 'You stay in it as an admin.', color: 'success' })
    open.value = false
  } catch (err: unknown) {
    toast.add({ title: 'Could not hand it over', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <UModal v-model:open="open">
    <template #content>
      <div
        class="p-6 space-y-4"
        data-testid="transfer-modal"
      >
        <div class="flex items-center gap-3">
          <div class="flex items-center justify-center size-10 rounded-xl bg-amber-100 dark:bg-amber-900/30">
            <UIcon
              name="i-lucide-crown"
              class="size-5 text-amber-500"
            />
          </div>
          <div>
            <h3 class="text-base font-semibold">
              Transfer ownership
            </h3>
            <p class="text-sm text-muted mt-0.5">
              Hand {{ org.name }} over to one of its admins
            </p>
          </div>
        </div>

        <p class="text-sm text-muted">
          They become its owner: its plan, credits and payment, and whether it is deleted, are theirs.
          You stay in it as an admin, and only they can make you owner again.
        </p>

        <UAlert
          v-if="admins.length === 0"
          color="neutral"
          variant="subtle"
          icon="i-lucide-info"
          title="No admin yet"
          description="Ownership goes to an admin. Make the person an admin first, in the member list."
        />

        <template v-else>
          <UFormField label="New owner">
            <USelect
              v-model="to"
              :items="admins"
              placeholder="Choose an admin"
              class="w-full"
            />
          </UFormField>
          <UFormField :label="`Type ${org.name} to confirm`">
            <UInput
              v-model="confirmation"
              class="w-full"
              autocomplete="off"
            />
          </UFormField>
          <UFormField
            v-if="hasPassword"
            label="Your password"
          >
            <UInput
              v-model="password"
              type="password"
              class="w-full"
              autocomplete="current-password"
            />
          </UFormField>
        </template>

        <div class="flex justify-end gap-2">
          <UButton
            label="Cancel"
            color="neutral"
            variant="outline"
            @click="open = false"
          />
          <UButton
            label="Transfer ownership"
            icon="i-lucide-crown"
            color="warning"
            :disabled="!ready"
            :loading="isPending"
            @click="onConfirm"
          />
        </div>
      </div>
    </template>
  </UModal>
</template>
