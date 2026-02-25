<script setup lang="ts">
definePageMeta({ layout: false })

const auth = useAuthStore()
const toast = useToast()

if (auth.isLoggedIn) {
  await navigateTo('/dashboard', { replace: true })
}

const loading = ref(false)
const form = reactive({ name: '', email: '', password: '' })

async function onSubmit() {
  loading.value = true
  try {
    await auth.register(form.email, form.password, form.name || undefined)
    await navigateTo('/dashboard', { replace: true })
  } catch (err: unknown) {
    const msg = (err as { data?: { error?: { message?: string } } })?.data?.error?.message
      ?? 'Registration failed. Please try again.'
    toast.add({ title: 'Error', description: msg, color: 'error' })
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="min-h-screen flex items-center justify-center bg-gray-50 dark:bg-gray-950">
    <UCard class="w-full max-w-sm">
      <template #header>
        <div class="text-center">
          <h1 class="text-2xl font-bold">Create your account</h1>
          <p class="text-sm text-muted mt-1">Start building AI agents today</p>
        </div>
      </template>

      <UForm :state="form" class="space-y-4" @submit="onSubmit">
        <UFormField label="Name" name="name">
          <UInput
            v-model="form.name"
            type="text"
            placeholder="Your name"
            autocomplete="name"
            class="w-full"
          />
        </UFormField>

        <UFormField label="Email" name="email">
          <UInput
            v-model="form.email"
            type="email"
            placeholder="you@example.com"
            autocomplete="email"
            class="w-full"
          />
        </UFormField>

        <UFormField label="Password" name="password">
          <UInput
            v-model="form.password"
            type="password"
            placeholder="Min. 8 characters"
            autocomplete="new-password"
            class="w-full"
          />
        </UFormField>

        <UButton type="submit" class="w-full" :loading="loading">
          Create account
        </UButton>
      </UForm>

      <template #footer>
        <p class="text-center text-sm text-muted">
          Already have an account?
          <NuxtLink to="/login" class="text-primary font-medium hover:underline">
            Sign in
          </NuxtLink>
        </p>
      </template>
    </UCard>
  </div>
</template>
