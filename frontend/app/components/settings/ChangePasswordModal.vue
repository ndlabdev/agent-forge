<script setup lang="ts">
import type { FormSubmitEvent } from '@nuxt/ui'
import { changePasswordSchema, type ChangePasswordForm } from '~/validations/user'
import { useChangePasswordMutation } from '~/queries/useUser'

const open = defineModel<boolean>('open', { default: false })

const { mutate: changePassword, isPending } = useChangePasswordMutation()
const toast = useToast()

const form = reactive<ChangePasswordForm>({
  current_password: '',
  new_password: '',
  confirm_password: ''
})

function onSubmit(event: FormSubmitEvent<ChangePasswordForm>) {
  changePassword({
    current_password: event.data.current_password,
    new_password: event.data.new_password
  }, {
    onSuccess: () => {
      toast.add({ title: 'Password updated', description: 'Use your new password next time you log in.', color: 'success' })
      open.value = false
    },
    onError: (err: unknown) => {
      toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to change password'), color: 'error' })
    }
  })
}

watch(open, (val) => {
  if (!val) {
    form.current_password = ''
    form.new_password = ''
    form.confirm_password = ''
  }
})
</script>

<template>
  <UModal
    v-model:open="open"
    title="Change Password"
    :ui="{ footer: 'justify-end' }"
  >
    <template #body>
      <UForm
        id="password-form"
        :schema="changePasswordSchema"
        :state="form"
        class="space-y-4"
        @submit="onSubmit"
      >
        <UFormField
          label="Current Password"
          name="current_password"
          required
        >
          <UInput
            v-model="form.current_password"
            type="password"
            placeholder="Enter current password"
            class="w-full"
          />
        </UFormField>

        <UFormField
          label="New Password"
          name="new_password"
          required
        >
          <UInput
            v-model="form.new_password"
            type="password"
            placeholder="Min 8 characters"
            class="w-full"
          />
        </UFormField>

        <UFormField
          label="Confirm New Password"
          name="confirm_password"
          required
        >
          <UInput
            v-model="form.confirm_password"
            type="password"
            placeholder="Confirm new password"
            class="w-full"
          />
        </UFormField>
      </UForm>
    </template>

    <template #footer>
      <UButton
        label="Cancel"
        color="neutral"
        variant="outline"
        @click="open = false"
      />
      <UButton
        type="submit"
        form="password-form"
        label="Update Password"
        :loading="isPending"
      />
    </template>
  </UModal>
</template>
