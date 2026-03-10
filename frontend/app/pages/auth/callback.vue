<script setup lang="ts">
import type { ApiResponse, AuthTokens } from '~/types/api'

definePageMeta({ layout: 'auth' })

const toast = useToast()
const config = useRuntimeConfig()
const route = useRoute()
const accessToken = useState<string | null>('access-token', () => null)

onMounted(async () => {
  const code = route.query.code as string | undefined
  const state = route.query.state as string | undefined

  if (!code || !state) {
    toast.add({ title: 'Error', description: 'Invalid OAuth callback', color: 'error' })
    await navigateTo('/login', { replace: true })
    return
  }

  const provider = state.startsWith('google:') ? 'google' : state.startsWith('github:') ? 'github' : null
  if (!provider) {
    toast.add({ title: 'Error', description: 'Unknown OAuth provider', color: 'error' })
    await navigateTo('/login', { replace: true })
    return
  }

  try {
    const res = await $fetch<ApiResponse<AuthTokens>>(`/auth/${provider}/callback`, {
      baseURL: config.public.apiBase,
      method: 'POST',
      credentials: 'include',
      params: { code, state }
    })

    accessToken.value = res.data.access_token
    await navigateTo('/', { replace: true })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'OAuth login failed. Please try again.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
    await navigateTo('/login', { replace: true })
  }
})
</script>

<template>
  <div class="flex items-center justify-center min-h-screen">
    <div class="text-center">
      <UIcon
        name="i-lucide-loader-2"
        class="w-8 h-8 animate-spin text-primary"
      />
      <p class="mt-4 text-sm text-muted">
        Signing you in...
      </p>
    </div>
  </div>
</template>
