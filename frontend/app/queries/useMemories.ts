import type { AgentMemory, MemoryKind, MemoryListResponse } from '~/types/memory'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useMemoriesQuery(
  agentId: MaybeRefOrGetter<string>,
  kind: MaybeRefOrGetter<MemoryKind>,
  search: MaybeRefOrGetter<string> = ''
) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => [...queryKeys.memories.byAgent(toValue(agentId)), toValue(kind), toValue(search)] as const),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const params = new URLSearchParams({ kind: toValue(kind), limit: '20' })
      const q = toValue(search).trim()
      if (q) params.set('q', q)
      if (pageParam) params.set('cursor', pageParam)
      return api<MemoryListResponse>(`/agents/${toValue(agentId)}/memories?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    placeholderData: prev => prev
  })
}

/** Every change to an agent's memory: add, change, keep, delete, clear. */
export function useMemoryMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()
  const base = () => `/agents/${toValue(agentId)}/memories`

  return useMutation({
    mutationFn: (op:
      | { type: 'add', content: string, pinned: boolean }
      | { type: 'change', id: string, content?: string, pinned?: boolean }
      | { type: 'keep', id: string }
      | { type: 'delete', id: string }
      | { type: 'clear', kind: MemoryKind }
    ) => {
      switch (op.type) {
        case 'add': return api<ApiResponse<AgentMemory>>(base(), { method: 'POST', body: { content: op.content, pinned: op.pinned } })
        case 'change': return api<ApiResponse<AgentMemory>>(`${base()}/${op.id}`, { method: 'PATCH', body: { content: op.content, pinned: op.pinned } })
        case 'keep': return api<ApiResponse<AgentMemory>>(`${base()}/${op.id}/keep`, { method: 'POST' })
        case 'delete': return api(`${base()}/${op.id}`, { method: 'DELETE' })
        case 'clear': return api(`${base()}?kind=${op.kind}`, { method: 'DELETE' })
      }
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.memories.byAgent(toValue(agentId)) })
    }
  })
}
