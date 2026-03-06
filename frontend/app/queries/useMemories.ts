import type { MemoryListResponse } from '~/types/memory'
import { queryKeys } from '~/queries/keys'

export function useMemoriesQuery(agentId: MaybeRefOrGetter<string>, page: MaybeRefOrGetter<number> = 1) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.memories.byAgent(toValue(agentId), toValue(page))),
    queryFn: () =>
      api<MemoryListResponse>(`/agents/${toValue(agentId)}/memories?page=${toValue(page)}&limit=10`),
    staleTime: 60_000,
    placeholderData: (prev: MemoryListResponse | undefined) => prev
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
