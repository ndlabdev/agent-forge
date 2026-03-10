<script setup lang="ts">
import { useLeaveOrgMutation } from '~/queries/useOrg'
import { getErrorMessage } from '~/utils/error'

const open = defineModel<boolean>('open', { default: false })

const toast = useToast()
const { mutateAsync, isPending } = useLeaveOrgMutation()

async function onConfirm() {
  try {
    await mutateAsync()
    toast.add({ title: 'You left the organization', color: 'success' })
    open.value = false
  } catch (err: unknown) {
    toast.add({ title: 'Failed to leave', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <UModal v-model:open="open">
    <template #content>
      <div class="p-6 space-y-4">
        <div class="flex items-center gap-3">
          <div class="flex items-center justify-center size-10 rounded-xl bg-red-100 dark:bg-red-900/30">
            <UIcon
              name="i-lucide-log-out"
              class="size-5 text-red-500"
            />
          </div>
          <div>
            <h3 class="text-base font-semibold">
              Leave Organization
            </h3>
            <p class="text-sm text-muted mt-0.5">
              This action cannot be undone
            </p>
          </div>
        </div>

        <p class="text-sm text-muted">
          You will lose access to all shared agents and resources. You'll need a new invitation to rejoin.
        </p>

        <div class="flex justify-end gap-2">
          <UButton
            label="Cancel"
            color="neutral"
            variant="outline"
            @click="open = false"
          />
          <UButton
            label="Leave"
            icon="i-lucide-log-out"
            color="error"
            :loading="isPending"
            @click="onConfirm"
          />
        </div>
      </div>
    </template>
  </UModal>
</template>
