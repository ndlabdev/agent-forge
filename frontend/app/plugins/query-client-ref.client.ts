import type { QueryClient } from '@tanstack/vue-query'

export default defineNuxtPlugin({
  name: 'query-client-ref',
  dependsOn: ['nuxt-query:plugin'],
  setup(nuxtApp) {
    setAppQueryClient(nuxtApp.$queryClient as QueryClient)
  }
})
