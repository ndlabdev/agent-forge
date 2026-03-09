<script setup lang="ts">
import { useDeleteAccountMutation } from '~/queries/useUser'

const props = defineProps<{
  hasPassword: boolean
}>()

const open = defineModel<boolean>('open', { default: false })

const { mutate: deleteAccount, isPending } = useDeleteAccountMutation()
const toast = useToast()

const password = ref('')
const confirmation = ref('')

const canSubmit = computed(() => {
  if (confirmation.value !== 'DELETE') return false
  if (props.hasPassword && !password.value) return false
  return true
})

function handleDelete() {
  if (!canSubmit.value) return

  deleteAccount({
    confirmation: confirmation.value,
    password: props.hasPassword ? password.value : undefined
  }, {
    onSuccess: () => {
      toast.add({ title: 'Account deleted', description: 'Your account has been permanently removed.', color: 'success' })
    },
    onError: (err: unknown) => {
      toast.add({ title: 'Failed to delete account', description: getErrorMessage(err, 'Please try again.'), color: 'error' })
    }
  })
}

watch(open, (val) => {
  if (!val) {
    password.value = ''
    confirmation.value = ''
  }
})
</script>

<template>
  <UModal
    v-model:open="open"
    title="Delete Account"
    description="This action is permanent and cannot be undone."
    :ui="{ footer: 'justify-end' }"
  >
    <template #body>
      <div class="space-y-4">
        <div class="rounded-lg border border-red-200 dark:border-red-900/50 bg-red-50 dark:bg-red-950/20 p-3">
          <div class="flex gap-2.5">
            <UIcon
              name="i-lucide-triangle-alert"
              class="size-5 text-red-500 shrink-0 mt-0.5"
            />
            <div class="text-sm text-red-700 dark:text-red-300">
              <p class="font-medium">
                This will permanently delete:
              </p>
              <ul class="mt-1.5 space-y-0.5 text-xs list-disc list-inside text-red-600 dark:text-red-400">
                <li>All your agents and their configurations</li>
                <li>All run history and analytics data</li>
                <li>Workflows, schedules, and API keys</li>
                <li>Credits and billing history</li>
              </ul>
            </div>
          </div>
        </div>

        <UFormField
          v-if="hasPassword"
          label="Password"
          name="password"
          required
        >
          <UInput
            v-model="password"
            type="password"
            placeholder="Enter your password"
            class="w-full"
          />
        </UFormField>

        <UFormField
          label="Confirmation"
          name="confirmation"
          required
          help="Type DELETE to confirm"
        >
          <UInput
            v-model="confirmation"
            placeholder="Type DELETE to confirm"
            class="w-full"
          />
        </UFormField>
      </div>
    </template>

    <template #footer>
      <UButton
        label="Cancel"
        color="neutral"
        variant="outline"
        @click="open = false"
      />
      <UButton
        label="Delete my account"
        color="error"
        :disabled="!canSubmit"
        :loading="isPending"
        @click="handleDelete"
      />
    </template>
  </UModal>
</template>
