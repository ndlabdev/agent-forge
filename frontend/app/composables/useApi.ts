export function useApi() {
  const config = useRuntimeConfig()
  const auth = useAuthStore()

  const $api = $fetch.create({
    baseURL: config.public.apiBase,
    credentials: 'include',
    onRequest({ options }) {
      if (auth.accessToken) {
        const headers = new Headers(options.headers as HeadersInit | undefined)
        headers.set('Authorization', `Bearer ${auth.accessToken}`)
        options.headers = headers
      }
    },
    async onResponseError({ response }) {
      if (response.status === 401) {
        await auth.refresh()
      }
    }
  })

  return { $api }
}
