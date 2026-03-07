<script setup lang="ts">
import type { FormSubmitEvent } from '@nuxt/ui'
import { loginSchema, type LoginForm } from '~/validations/auth'
import { useLoginMutation } from '~/queries/useAuth'

definePageMeta({ layout: 'auth' })

const { mutateAsync: login, isPending: loading } = useLoginMutation()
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
  name: 'email',
  type: 'text' as const,
  label: 'Email',
  placeholder: 'Enter your email'
}, {
  name: 'password',
  label: 'Password',
  type: 'password' as const,
  placeholder: 'Enter your password'
}]

async function onSubmit(payload: FormSubmitEvent<LoginForm>) {
  loading.value = true
  try {
    await login({ email: payload.data.email, password: payload.data.password })
    await navigateTo('/', { replace: true })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Login failed. Please check your credentials.')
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
    :schema="loginSchema"
    title="Welcome back"
    icon="i-lucide-lock"
    :loading="loading"
    @submit="onSubmit"
  >
    <template #description>
      Don't have an account?
      <ULink
        to="/register"
        class="text-primary font-medium"
      >
        Sign up
      </ULink>.
    </template>

    <template #footer>
      By signing in, you agree to our
      <ULink
        to="/"
        class="text-primary font-medium"
      >
        Terms of Service
      </ULink>.
    </template>
  </UAuthForm>
</template>
