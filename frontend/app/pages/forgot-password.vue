<script setup lang="ts">
import type { FormSubmitEvent, AuthFormField } from '@nuxt/ui'
import { forgotPasswordSchema, type ForgotPasswordForm } from '~/validations/auth'
import { useForgotPasswordMutation } from '~/queries/useAuth'

definePageMeta({ layout: 'auth' })

const { mutateAsync: forgotPassword, isPending: loading } = useForgotPasswordMutation()
const toast = useToast()
const submitted = ref(false)

const fields: AuthFormField[] = [{
  name: 'email',
  type: 'text' as const,
  label: 'Email',
  placeholder: 'Enter your email'
}]

async function onSubmit(payload: FormSubmitEvent<ForgotPasswordForm>) {
  try {
    await forgotPassword({ email: payload.data.email })
    submitted.value = true
    toast.add({ title: 'Email sent', description: 'Check your inbox for reset instructions.', color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Something went wrong. Please try again.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}
</script>

<template>
  <div
    v-if="submitted"
    class="text-center space-y-4"
  >
    <div class="w-12 h-12 bg-green-100 dark:bg-green-900/30 rounded-full flex items-center justify-center mx-auto">
      <UIcon
        name="i-lucide-mail-check"
        class="w-6 h-6 text-green-600 dark:text-green-400"
      />
    </div>
    <h2 class="text-xl font-semibold text-gray-900 dark:text-white">
      Check your email
    </h2>
    <p class="text-sm text-gray-500 dark:text-gray-400">
      We've sent password reset instructions to your email address.
    </p>
    <UButton
      to="/login"
      variant="outline"
      class="mt-4"
    >
      Back to login
    </UButton>
  </div>

  <UAuthForm
    v-else
    :fields="fields"
    :schema="forgotPasswordSchema"
    title="Forgot password?"
    icon="i-lucide-key-round"
    :submit="{ label: 'Send reset link' }"
    :loading="loading"
    @submit="onSubmit"
  >
    <template #description>
      Enter your email and we'll send you a link to reset your password.
    </template>

    <template #footer>
      Remember your password?
      <ULink
        to="/login"
        class="text-primary font-medium"
      >
        Back to login
      </ULink>.
    </template>
  </UAuthForm>
</template>
