import type { MemoryListResponse } from '~/types/memory'
import { queryKeys } from '~/queries/keys'

export function useMemoriesQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.memories.byAgent(toValue(agentId))),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const params = new URLSearchParams({ limit: '20' })
      if (pageParam) params.set('cursor', pageParam)
      return api<MemoryListResponse>(`/agents/${toValue(agentId)}/memories?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined
  })
}

export function useDeleteMemoryMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ agentId, memoryId }: { agentId: string, memoryId: string }) =>
      api(`/agents/${agentId}/memories/${memoryId}`, { method: 'DELETE' }),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.memories.byAgent(variables.agentId) })
    }
  })
}

export function useClearMemoriesMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (agentId: string) =>
      api(`/agents/${agentId}/memories`, { method: 'DELETE' }),
    onSuccess: (_data, agentId) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.memories.byAgent(agentId) })
    }
  })
}
