<script setup lang="ts">
import { useDeleteOrgMutation, useDeletePreviewQuery } from '~/queries/useOrg'
import { useUserQuery } from '~/queries/useUser'
import { getErrorMessage } from '~/utils/error'

// Deleting the organization (backend orgs.delete_org): what it ends, read
// first; confirmed by typing its name, and the password of an account with one.
const open = defineModel<boolean>('open', { default: false })

const toast = useToast()
const { data: previewData, isLoading } = useDeletePreviewQuery(open)
const preview = computed(() => previewData.value?.data ?? null)
const { data: userData } = useUserQuery()
const hasPassword = computed(() => !!userData.value?.data?.has_password)
const { mutateAsync, isPending } = useDeleteOrgMutation()

const confirmation = ref('')
const password = ref('')
const ready = computed(() => !!preview.value && confirmation.value.trim() === preview.value.name
  && (!hasPassword.value || !!password.value))

watch(open, (isOpen) => {
  if (!isOpen) {
    confirmation.value = ''
    password.value = ''
  }
})

async function onConfirm() {
  try {
    await mutateAsync({ confirmation: confirmation.value, password: password.value || null })
    toast.add({ title: 'Organization deleted', color: 'success' })
    open.value = false
  } catch (err: unknown) {
    toast.add({ title: 'Failed to delete', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <UModal v-model:open="open">
    <template #content>
      <div
        class="p-6 space-y-4"
        data-testid="delete-org-modal"
      >
        <div class="flex items-center gap-3">
          <div class="flex items-center justify-center size-10 rounded-xl bg-red-100 dark:bg-red-900/30">
            <UIcon
              name="i-lucide-trash-2"
              class="size-5 text-red-500"
            />
          </div>
          <div>
            <h3 class="text-base font-semibold">
              Delete Organization
            </h3>
            <p class="text-sm text-muted mt-0.5">
              This can't be undone
            </p>
          </div>
        </div>

        <USkeleton
          v-if="isLoading"
          class="h-28 rounded-xl"
        />
        <template v-else-if="preview">
          <ul class="text-sm space-y-1.5">
            <li
              v-if="preview.credits > 0"
              class="flex gap-2 text-red-600 dark:text-red-400"
            >
              <UIcon
                name="i-lucide-coins"
                class="size-4 mt-0.5 shrink-0"
              />
              Its {{ preview.credits.toLocaleString() }} remaining credits are lost — not refunded or moved.
            </li>
            <li
              v-if="preview.subscription_active"
              class="flex gap-2 text-red-600 dark:text-red-400"
            >
              <UIcon
                name="i-lucide-credit-card"
                class="size-4 mt-0.5 shrink-0"
              />
              Its {{ preview.tier }} subscription is cancelled now; the current period isn't refunded.
            </li>
            <li class="flex gap-2 text-muted">
              <UIcon
                name="i-lucide-users"
                class="size-4 mt-0.5 shrink-0"
              />
              {{ preview.members }} {{ preview.members === 1 ? 'person leaves' : 'people leave' }} it, and are told.
            </li>
            <li class="flex gap-2 text-muted">
              <UIcon
                name="i-lucide-bot"
                class="size-4 mt-0.5 shrink-0"
              />
              Its {{ preview.agents }} {{ preview.agents === 1 ? 'agent stops' : 'agents stop' }}, with its secrets and tools<template v-if="preview.unattended">
                — and {{ preview.unattended }} schedule{{ preview.unattended === 1 ? '' : 's' }}, webhook{{ preview.unattended === 1 ? '' : 's' }} or widget{{ preview.unattended === 1 ? '' : 's' }} running them
              </template>.
            </li>
            <li
              v-if="preview.pending_invitations"
              class="flex gap-2 text-muted"
            >
              <UIcon
                name="i-lucide-mail-x"
                class="size-4 mt-0.5 shrink-0"
              />
              {{ preview.pending_invitations }} pending invitation{{ preview.pending_invitations === 1 ? ' is' : 's are' }} taken back.
            </li>
          </ul>
          <p class="text-xs text-muted">
            Everyone's personal agents stay as they are. To keep it going without you, transfer ownership instead.
          </p>

          <UFormField :label="`Type ${preview.name} to confirm`">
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
            label="Delete Organization"
            icon="i-lucide-trash-2"
            color="error"
            :disabled="!ready"
            :loading="isPending"
            @click="onConfirm"
          />
        </div>
      </div>
    </template>
  </UModal>
</template>
