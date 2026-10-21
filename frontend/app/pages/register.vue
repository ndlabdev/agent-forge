<script setup lang="ts">
import type { FormSubmitEvent } from '@nuxt/ui'
import { registerSchema, type RegisterForm } from '~/validations/auth'
import { useRegisterMutation } from '~/queries/useAuth'

definePageMeta({ layout: 'auth' })

const { mutateAsync: register, isPending: loading } = useRegisterMutation()
const toast = useToast()
const config = useRuntimeConfig()
const route = useRoute()

const providers = [{
  label: 'Google',
  icon: 'i-simple-icons-google',
  onClick: () => { window.location.href = `${config.public.apiBase}/auth/google` }
}, {
  label: 'GitHub',
  icon: 'i-simple-icons-github',
  onClick: () => { window.location.href = `${config.public.apiBase}/auth/github` }
}]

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
  try {
    await register({
      email: payload.data.email,
      password: payload.data.password,
      name: payload.data.name || undefined
    })
    toast.add({ title: 'Account created', description: 'We sent a verification email to your inbox.', color: 'success' })
    await navigateTo(safeNext(route.query.next), { replace: true })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Registration failed. Please try again.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}
</script>

<template>
  <UAuthForm
    :fields="fields"
    :providers="providers"
    :schema="registerSchema"
    title="Create an account"
    icon="i-lucide-user-plus"
    :submit="{ label: 'Create account' }"
    :loading="loading"
    @submit="onSubmit"
  >
    <template #description>
      Already have an account?
      <ULink
        :to="{ path: '/login', query: route.query.next ? { next: route.query.next } : {} }"
        class="text-primary font-medium"
      >Sign in</ULink>.
    </template>

    <template #footer>
      By signing up, you agree to our
      <ULink
        to="/terms"
        class="text-primary font-medium"
      >Terms of Service</ULink>.
    </template>
  </UAuthForm>
</template>
