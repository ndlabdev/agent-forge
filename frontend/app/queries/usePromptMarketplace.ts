import { keepPreviousData } from '@tanstack/vue-query'
import type { MarketplacePrompt, PromptTemplateDetail } from '~/types/prompt'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

interface MarketplaceFilters {
  search?: string
  category?: string
  tag?: string
}

export function usePromptMarketplaceQuery(filters: MaybeRef<MarketplaceFilters> = {}) {
  const { api } = useApi()
  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.promptMarketplace.list(toValue(filters))),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const f = toValue(filters)
      const params = new URLSearchParams({ limit: '20' })
      if (f.search) params.set('search', f.search)
      if (f.category) params.set('category', f.category)
      if (f.tag) params.set('tag', f.tag)
      if (pageParam) params.set('cursor', pageParam)
      return api<ApiResponse<MarketplacePrompt[]>>(`/marketplace/prompts?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    placeholderData: keepPreviousData
  })
}

export function useMarketplacePromptQuery(slug: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.promptMarketplace.detail(toValue(slug))),
    queryFn: () => api<ApiResponse<MarketplacePrompt>>(`/marketplace/prompts/${toValue(slug)}`)
  })
}

export function useClonePromptMutation() {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      api<ApiResponse<PromptTemplateDetail>>(`/marketplace/prompts/${id}/clone`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.prompts.all })
    }
  })
}
