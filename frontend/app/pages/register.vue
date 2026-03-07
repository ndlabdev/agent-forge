<script setup lang="ts">
import type { FormSubmitEvent } from '@nuxt/ui'
import { registerSchema, type RegisterForm } from '~/validations/auth'
import { useRegisterMutation } from '~/queries/useAuth'

definePageMeta({ layout: 'auth' })

const { mutateAsync: register, isPending: loading } = useRegisterMutation()
const toast = useToast()
const config = useRuntimeConfig()

const providers = [
  {
    label: 'Continue with Google',
    icon: 'i-simple-icons-google',
    color: 'neutral' as const,
    variant: 'outline' as const,
    onClick: () => { window.location.href = `${config.public.apiBase}/auth/google` }
  },
  {
    label: 'Continue with GitHub',
    icon: 'i-simple-icons-github',
    color: 'neutral' as const,
    variant: 'outline' as const,
    onClick: () => { window.location.href = `${config.public.apiBase}/auth/github` }
  }
]

const fields = [{
  name: 'name',
  type: 'text' as const,
  label: 'Name',
  placeholder: 'Enter your name'
}, {
  name: 'email',
  type: 'text' as const,
  label: 'Email',
  placeholder: 'Enter your email'
}, {
  name: 'password',
  label: 'Password',
  type: 'password' as const,
  placeholder: 'Create a password'
}]

async function onSubmit(payload: FormSubmitEvent<RegisterForm>) {
  loading.value = true
  try {
    await register({
      email: payload.data.email,
      password: payload.data.password,
      name: payload.data.name || undefined
    })
    toast.add({ title: 'Account created', description: 'We sent a verification email to your inbox.', color: 'success' })
    await navigateTo('/', { replace: true })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Registration failed. Please try again.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <UAuthForm
    :fields="fields"
    :providers="providers"
    :schema="registerSchema"
    title="Create an account"
    :submit="{ label: 'Create account' }"
    :loading="loading"
    @submit="onSubmit"
  >
    <template #description>
      Already have an account?
      <ULink
        to="/login"
        class="text-primary font-medium"
      >
        Login
      </ULink>.
    </template>

    <template #footer>
      By signing up, you agree to our
      <ULink
        to="/"
        class="text-primary font-medium"
      >
        Terms of Service
      </ULink>.
    </template>
  </UAuthForm>
</template>
