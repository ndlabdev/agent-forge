<script setup lang="ts">
import * as v from 'valibot'

definePageMeta({ layout: 'auth' })

const { isLoggedIn, register } = useAuth()
const toast = useToast()

if (isLoggedIn.value) {
  await navigateTo('/', { replace: true })
}

const schema = v.object({
  name: v.optional(v.string()),
  email: v.pipe(v.string(), v.email('Invalid email')),
  password: v.pipe(v.string(), v.minLength(8, 'Min 8 characters'))
})

const loading = ref(false)
const showPassword = ref(false)
const form = reactive({ name: '', email: '', password: '' })

async function onSubmit() {
  loading.value = true
  try {
    await register(form.email, form.password, form.name || undefined)
    await navigateTo('/', { replace: true })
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
  <div>
    <!-- Header -->
    <div class="mb-8">
      <h1 class="text-2xl font-bold tracking-tight text-gray-900 dark:text-white">
        Create your account
      </h1>
      <p class="text-sm text-muted mt-1.5">
        Start building AI agents in minutes
      </p>
    </div>

    <!-- Form -->
    <UForm
      :schema="schema"
      :state="form"
      class="space-y-5"
      @submit="onSubmit"
    >
      <UFormField label="Name" name="name">
        <UInput
          v-model="form.name"
          type="text"
          placeholder="Your name"
          autocomplete="name"
          icon="i-lucide-user"
          size="lg"
          class="w-full"
        />
      </UFormField>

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

      <UFormField label="Password" name="password" hint="Min. 8 characters">
        <UInput
          v-model="form.password"
          :type="showPassword ? 'text' : 'password'"
          placeholder="Create a strong password"
          autocomplete="new-password"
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
        icon="i-lucide-user-plus"
        size="lg"
        class="w-full"
        :loading="loading"
      >
        Create account
      </UButton>
    </UForm>

    <!-- Divider -->
    <USeparator label="or" class="my-6" />

    <!-- Footer -->
    <p class="text-center text-sm text-muted">
      Already have an account?
      <NuxtLink to="/login" class="text-primary font-semibold hover:underline">
        Sign in
      </NuxtLink>
    </p>
  </div>
</template>
