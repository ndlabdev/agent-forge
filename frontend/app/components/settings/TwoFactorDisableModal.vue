<script setup lang="ts">
import type { FormSubmitEvent } from '#ui/types'
import { twoFactorPasswordSchema, type TwoFactorPasswordForm } from '~/validations/auth'
import { useDisable2FAMutation } from '~/queries/useTwoFactor'

const open = defineModel<boolean>('open', { default: false })

const toast = useToast()
const disableMutation = useDisable2FAMutation()
const form = reactive({ password: '' })

watch(open, (v) => {
  if (!v) form.password = ''
})

async function onSubmit(event: FormSubmitEvent<TwoFactorPasswordForm>) {
  try {
    await disableMutation.mutateAsync(event.data.password)
    toast.add({ title: 'Two-factor authentication disabled', color: 'success' })
    open.value = false
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to disable 2FA.'), color: 'error' })
  }
}
</script>

<template>
  <UModal
    v-model:open="open"
    :ui="{ content: 'sm:max-w-sm' }"
  >
    <template #header>
      <div class="flex items-center gap-2">
        <UIcon
          name="i-lucide-shield-off"
          class="size-5 text-red-500"
        />
        <h3 class="text-base font-semibold">
          Disable Two-Factor Authentication
        </h3>
      </div>
    </template>

    <template #body>
      <UForm
        :schema="twoFactorPasswordSchema"
        :state="form"
        class="space-y-4"
        @submit="onSubmit"
      >
        <p class="text-sm text-muted">
          This will remove the extra layer of security on your account. Enter your password to confirm.
        </p>
        <UFormField
          label="Password"
          name="password"
          required
        >
          <UInput
            v-model="form.password"
            type="password"
            placeholder="Enter your password"
            class="w-full"
            autofocus
          />
        </UFormField>
        <div class="flex justify-end gap-2">
          <UButton
            variant="ghost"
            color="neutral"
            @click="open = false"
          >
            Cancel
          </UButton>
          <UButton
            type="submit"
            color="error"
            :loading="disableMutation.isPending.value"
          >
            Disable 2FA
          </UButton>
        </div>
      </UForm>
    </template>
  </UModal>
</template>
