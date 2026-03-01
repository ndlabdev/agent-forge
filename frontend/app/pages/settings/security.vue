<script setup lang="ts">
import type { FormSubmitEvent } from '@nuxt/ui'
import { changePasswordSchema, type ChangePasswordForm } from '~/validations/user'
import { useChangePasswordMutation } from '~/queries/useUser'

definePageMeta({ middleware: 'auth' })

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
      form.current_password = ''
      form.new_password = ''
      form.confirm_password = ''
      toast.add({ title: 'Password updated', description: 'Use your new password next time you log in.', color: 'success' })
    },
    onError: (err: unknown) => {
      toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to change password'), color: 'error' })
    }
  })
}
</script>

<template>
  <UDashboardPanel id="settings-security">
    <template #header>
      <UDashboardNavbar title="Change Password">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-xl">
        <UForm
          :schema="changePasswordSchema"
          :state="form"
          class="space-y-5"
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
              placeholder="Enter new password (min 8 characters)"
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

          <div class="flex justify-end gap-3 pt-2">
            <UButton
              color="neutral"
              variant="outline"
              to="/settings"
            >
              Cancel
            </UButton>
            <UButton
              type="submit"
              :loading="isPending"
            >
              Update Password
            </UButton>
          </div>
        </UForm>
      </div>
    </template>
  </UDashboardPanel>
</template>
