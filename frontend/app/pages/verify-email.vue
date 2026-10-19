<script setup lang="ts">
import { useVerifyEmailMutation } from '~/queries/useAuth'

definePageMeta({ layout: 'auth' })

const route = useRoute()
const { mutate: verifyEmail, isPending, isSuccess, isError } = useVerifyEmailMutation()
const errorMessage = ref('')

onMounted(() => {
  const token = route.query.token as string | undefined
  if (!token) {
    errorMessage.value = 'No verification token provided.'
    return
  }

  verifyEmail(token, {
    onError: (err: unknown) => {
      errorMessage.value = getErrorMessage(err, 'Verification failed. The link may have expired.')
    }
  })
})
</script>

<template>
  <div class="flex flex-col items-center justify-center text-center space-y-4 max-w-md mx-auto px-4">
    <!-- Loading -->
    <template v-if="isPending">
      <div class="flex items-center justify-center w-16 h-16 rounded-full bg-primary-100 dark:bg-primary-900/30">
        <UIcon
          name="i-lucide-loader-2"
          class="w-8 h-8 text-primary-500 animate-spin"
        />
      </div>
      <h1 class="text-xl font-bold">
        Verifying your email...
      </h1>
      <p class="text-sm text-muted">
        Please wait while we verify your email address.
      </p>
    </template>

    <!-- Success -->
    <template v-else-if="isSuccess">
      <div class="flex items-center justify-center w-16 h-16 rounded-full bg-green-100 dark:bg-green-900/30">
        <UIcon
          name="i-lucide-check-circle"
          class="w-8 h-8 text-green-500"
        />
      </div>
      <h1 class="text-xl font-bold">
        Email verified!
      </h1>
      <p class="text-sm text-muted">
        Your email has been verified successfully. You now have full access to AgentForge.
      </p>
      <UButton
        to="/dashboard"
        color="primary"
        class="mt-2"
      >
        Go to Dashboard
      </UButton>
    </template>

    <!-- Error -->
    <template v-else-if="isError || errorMessage">
      <div class="flex items-center justify-center w-16 h-16 rounded-full bg-red-100 dark:bg-red-900/30">
        <UIcon
          name="i-lucide-x-circle"
          class="w-8 h-8 text-red-500"
        />
      </div>
      <h1 class="text-xl font-bold">
        Verification failed
      </h1>
      <p class="text-sm text-muted">
        {{ errorMessage }}
      </p>
      <div class="flex gap-3 mt-2">
        <UButton
          to="/settings"
          color="neutral"
          variant="outline"
        >
          Go to Settings
        </UButton>
        <UButton
          to="/login"
          color="primary"
        >
          Log in
        </UButton>
      </div>
    </template>
  </div>
</template>
