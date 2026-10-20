import { keepPreviousData } from '@tanstack/vue-query'
import type { AgentOut } from '~/types/agent'
import type { ApiResponse } from '~/types/api'
import type { GalleryCard, GalleryCheck, GalleryFilters, GalleryListing, InstallBody, InstallMeta } from '~/types/gallery'
import { queryKeys } from '~/queries/keys'

export function useGalleryQuery(filters: MaybeRefOrGetter<GalleryFilters>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.gallery.list({ ...toValue(filters) })),
    queryFn: () => {
      const params = new URLSearchParams()
      for (const [key, value] of Object.entries(toValue(filters))) {
        if (value) params.set(key, String(value))
      }
      const qs = params.toString()
      return api<ApiResponse<GalleryCard[]> & { meta: { categories: Record<string, number>, total: number } }>(
        `/gallery${qs ? `?${qs}` : ''}`)
    },
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000
  })
}

export function useGalleryListingQuery(slug: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.gallery.detail(toValue(slug))),
    queryFn: () => api<ApiResponse<GalleryListing>>(`/gallery/${encodeURIComponent(toValue(slug))}`),
    staleTime: 5 * 60_000
  })
}

/** What installing the listing needs from this account (signed in only). */
export function useGalleryCheckQuery(slug: MaybeRefOrGetter<string>, orgAgent: MaybeRefOrGetter<boolean>,
  enabled: MaybeRefOrGetter<boolean> = true) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.gallery.check(toValue(slug), toValue(orgAgent))),
    queryFn: () => api<ApiResponse<GalleryCheck>>(
      `/gallery/${encodeURIComponent(toValue(slug))}/check${toValue(orgAgent) ? '?org_agent=true' : ''}`),
    enabled: computed(() => toValue(enabled))
  })
}

export type InstallResult
  = | (ApiResponse<AgentOut> & { meta: InstallMeta })
    | (ApiResponse<{ kind: 'prompt', prompt_template_id: string, name: string }> & { meta: InstallMeta })

export function useInstallListingMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ slug, body }: { slug: string, body: InstallBody }) =>
      api<InstallResult>(`/gallery/${encodeURIComponent(slug)}/install`, { method: 'POST', body }),
    onSuccess: (_data, { slug }) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.prompts.all })
      queryClient.invalidateQueries({ queryKey: ['gallery', 'check', slug] })
    }
  })
}
