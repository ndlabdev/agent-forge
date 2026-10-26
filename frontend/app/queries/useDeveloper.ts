import { queryKeys } from '~/queries/keys'

/** The API's own spec: every route an API key may call, with its scopes
 * (backend api/v1/developer_docs.py). The routes change only with a deploy. */
export function useDeveloperSpecQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.developer.spec,
    queryFn: () => api<Record<string, unknown>>('/developer/openapi.json'),
    staleTime: 60 * 60_000
  })
}

/** Where the API answers, as callers outside the app write it: the address
 * the app itself calls (NUXT_PUBLIC_API_BASE), made absolute when it is a path. */
export function useApiBase(): string {
  const base = String(useRuntimeConfig().public.apiBase || '/api/v1').replace(/\/+$/, '')
  return /^https?:\/\//.test(base) ? base : `${useRequestURL().origin}${base.startsWith('/') ? '' : '/'}${base}`
}
