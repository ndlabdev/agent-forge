<script setup lang="ts">
import * as v from 'valibot'

definePageMeta({ layout: 'auth' })

const { isLoggedIn, login } = useAuth()
const toast = useToast()

if (isLoggedIn.value) {
  await navigateTo('/', { replace: true })
}

const schema = v.object({
  email: v.pipe(v.string(), v.email('Invalid email')),
  password: v.pipe(v.string(), v.minLength(1, 'Password is required'))
})

const loading = ref(false)
const showPassword = ref(false)
const form = reactive({ email: '', password: '' })

async function onSubmit() {
  loading.value = true
  try {
    await login(form.email, form.password)
    await navigateTo('/', { replace: true })
  } catch (err: unknown) {
    const msg = (err as { data?: { error?: { message?: string } } })?.data?.error?.message
      ?? 'Login failed. Please check your credentials.'
    toast.add({ title: 'Error', description: msg, color: 'error' })
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div>
    <!-- Header -->
    <div class="mb-8">
      <h1 class="text-2xl font-bold tracking-tight text-gray-900 dark:text-white">
        Welcome back
      </h1>
      <p class="text-sm text-muted mt-1.5">
        Sign in to your account to continue
      </p>
    </div>

    <!-- Form -->
    <UForm :schema="schema" :state="form" class="space-y-5" @submit="onSubmit">
      <UFormField label="Email address" name="email">
        <UInput
          v-model="form.email"
          type="email"
          placeholder="you@example.com"
          autocomplete="email"
          icon="i-lucide-mail"
          size="lg"
          class="w-full"
        />
      </UFormField>

      <UFormField label="Password" name="password">
        <UInput
          v-model="form.password"
          :type="showPassword ? 'text' : 'password'"
          placeholder="Enter your password"
          autocomplete="current-password"
          icon="i-lucide-lock"
          size="lg"
          class="w-full"
        >
          <template #trailing>
            <UButton
              :icon="showPassword ? 'i-lucide-eye-off' : 'i-lucide-eye'"
              color="neutral"
              variant="link"
              size="sm"
              :padded="false"
              @click="showPassword = !showPassword"
            />
          </template>
        </UInput>
      </UFormField>

      <UButton
        type="submit"
        icon="i-lucide-log-in"
        size="lg"
        class="w-full"
        :loading="loading"
      >
        Sign in
      </UButton>
    </UForm>

    <!-- Divider -->
    <USeparator label="or" class="my-6" />

    <!-- Footer -->
    <p class="text-center text-sm text-muted">
      Don't have an account?
      <NuxtLink to="/register" class="text-primary font-semibold hover:underline">
        Create one for free
      </NuxtLink>
    </p>
  </div>
</template>
