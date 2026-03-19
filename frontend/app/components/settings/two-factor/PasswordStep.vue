<script setup lang="ts">
import type { FormSubmitEvent } from '#ui/types'
import type { TwoFactorPasswordForm } from '~/validations/auth'
import { twoFactorPasswordSchema } from '~/validations/auth'

defineProps<{ loading: boolean }>()
const emit = defineEmits<{ submit: [data: TwoFactorPasswordForm] }>()

const passwordForm = reactive({ password: '' })

async function onSubmit(event: FormSubmitEvent<TwoFactorPasswordForm>) {
  emit('submit', event.data)
}
</script>

<template>
  <UForm
    :schema="twoFactorPasswordSchema"
    :state="passwordForm"
    class="space-y-4"
    @submit="onSubmit"
  >
    <p class="text-sm text-muted">
      Enter your password to begin 2FA setup.
    </p>
    <UFormField
      label="Password"
      name="password"
      required
    >
      <UInput
        v-model="passwordForm.password"
        type="password"
        placeholder="Enter your password"
        class="w-full"
        autofocus
      />
    </UFormField>
    <div class="flex justify-end">
      <UButton
        type="submit"
        :loading="loading"
      >
        Continue
      </UButton>
    </div>
  </UForm>
</template>
