<script setup lang="ts">
defineProps<{
  error: {
    statusCode: number
    message: string
  }
}>()

const ERROR_MAP: Record<number, { title: string, description: string, icon: string }> = {
  404: {
    title: 'Page not found',
    description: 'The page you are looking for does not exist or has been moved.',
    icon: 'i-lucide-file-question'
  },
  403: {
    title: 'Access denied',
    description: 'You do not have permission to access this page.',
    icon: 'i-lucide-shield-x'
  },
  500: {
    title: 'Server error',
    description: 'Something went wrong on our end. Please try again later.',
    icon: 'i-lucide-server-crash'
  }
}

const DEFAULT_ERROR = {
  title: 'Something went wrong',
  description: 'An unexpected error occurred. Please try again.',
  icon: 'i-lucide-circle-alert'
}

function handleClear() {
  clearError({ redirect: '/' })
}
</script>

<template>
  <div class="min-h-screen flex items-center justify-center bg-default p-6">
    <div class="max-w-md w-full text-center space-y-6">
      <div class="mx-auto w-16 h-16 rounded-full bg-red-100 dark:bg-red-900/30 flex items-center justify-center">
        <UIcon
          :name="(ERROR_MAP[error.statusCode] ?? DEFAULT_ERROR).icon"
          class="w-8 h-8 text-red-600 dark:text-red-400"
        />
      </div>

      <div class="space-y-2">
        <p class="text-sm font-medium text-muted">
          {{ error.statusCode }}
        </p>
        <h1 class="text-2xl font-bold">
          {{ (ERROR_MAP[error.statusCode] ?? DEFAULT_ERROR).title }}
        </h1>
        <p class="text-sm text-muted">
          {{ (ERROR_MAP[error.statusCode] ?? DEFAULT_ERROR).description }}
        </p>
      </div>

      <div class="flex justify-center gap-3">
        <UButton
          icon="i-lucide-arrow-left"
          variant="outline"
          color="neutral"
          @click="$router.back()"
        >
          Go back
        </UButton>
        <UButton
          icon="i-lucide-home"
          @click="handleClear"
        >
          Home
        </UButton>
      </div>
    </div>
  </div>
</template>
