import { keepPreviousData } from '@tanstack/vue-query'
import type { AgentOut, MarketplaceAgentOut, MarketplaceFilters } from '~/types/agent'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useMarketplaceQuery(filters: MaybeRef<MarketplaceFilters> = {}) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.marketplace.filtered(toValue(filters))),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const f = toValue(filters)
      const params = new URLSearchParams({ limit: '20' })
      if (f.search) params.set('search', f.search)
      if (f.model) params.set('model', f.model)
      if (f.tool) params.set('tool', f.tool)
      if (pageParam) params.set('cursor', pageParam)
      return api<ApiResponse<MarketplaceAgentOut[]>>(`/marketplace?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    placeholderData: keepPreviousData
  })
}

export function useMarketplaceAgentQuery(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.marketplace.detail(toValue(id))),
    queryFn: () => api<ApiResponse<MarketplaceAgentOut>>(`/marketplace/${toValue(id)}`)
  })
}

/** What a clone left out (tools this account can't use) and what it asks before using. */
export interface CloneMeta {
  left_out: string[]
  asks_before: string[]
}

export function useCloneAgentMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (agentId: string) =>
      api<ApiResponse<AgentOut> & { meta: CloneMeta }>(`/marketplace/${agentId}/clone`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.marketplace.all })
    }
  })
}
