import type { ReviewOut, ReviewCreate, ReviewUpdate, ReviewSummary } from '~/types/review'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

function invalidateReviewCaches(queryClient: ReturnType<typeof useQueryClient>, agentId: string) {
  queryClient.invalidateQueries({ queryKey: queryKeys.reviews.byAgent(agentId) })
  queryClient.invalidateQueries({ queryKey: queryKeys.reviews.summary(agentId) })
  queryClient.invalidateQueries({ queryKey: queryKeys.reviews.mine(agentId) })
  queryClient.invalidateQueries({ queryKey: queryKeys.marketplace.all })
  queryClient.invalidateQueries({ queryKey: queryKeys.marketplace.detail(agentId) })
}

export function useReviewsQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.reviews.byAgent(toValue(agentId))),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const params = new URLSearchParams({ limit: '20' })
      if (pageParam) params.set('cursor', pageParam)
      return api<ApiResponse<ReviewOut[]>>(`/marketplace/${toValue(agentId)}/reviews?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    staleTime: 60_000
  })
}

export function useReviewSummaryQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.reviews.summary(toValue(agentId))),
    queryFn: () => api<ApiResponse<ReviewSummary>>(`/marketplace/${toValue(agentId)}/reviews/summary`),
    staleTime: 60_000
  })
}

export function useMyReviewQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.reviews.mine(toValue(agentId))),
    queryFn: () => api<ApiResponse<ReviewOut | null>>(`/marketplace/${toValue(agentId)}/reviews/mine`),
    staleTime: 60_000
  })
}

export function useCreateReviewMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (body: ReviewCreate) =>
      api<ApiResponse<ReviewOut>>(`/marketplace/${toValue(agentId)}/reviews`, {
        method: 'POST',
        body
      }),
    onSuccess: () => invalidateReviewCaches(queryClient, toValue(agentId))
  })
}

export function useUpdateReviewMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (body: ReviewUpdate) =>
      api<ApiResponse<ReviewOut>>(`/marketplace/${toValue(agentId)}/reviews/mine`, {
        method: 'PUT',
        body
      }),
    onSuccess: () => invalidateReviewCaches(queryClient, toValue(agentId))
  })
}

export function useDeleteReviewMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: () =>
      api(`/marketplace/${toValue(agentId)}/reviews/mine`, { method: 'DELETE' }),
    onSuccess: () => invalidateReviewCaches(queryClient, toValue(agentId))
  })
}
