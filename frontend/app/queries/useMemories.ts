import type { AgentMemory, MemoryKind, MemoryListResponse, RememberedPerson } from '~/types/memory'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useMemoriesQuery(
  agentId: MaybeRefOrGetter<string>,
  kind: MaybeRefOrGetter<MemoryKind>,
  search: MaybeRefOrGetter<string> = '',
  subject: MaybeRefOrGetter<string | null> = null
) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => [...queryKeys.memories.byAgent(toValue(agentId)), toValue(kind), toValue(search), toValue(subject)] as const),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const params = new URLSearchParams({ kind: toValue(kind), limit: '20' })
      const q = toValue(search).trim()
      if (q) params.set('q', q)
      const who = toValue(subject)
      if (who) params.set('subject', who)
      if (pageParam) params.set('cursor', pageParam)
      return api<MemoryListResponse>(`/agents/${toValue(agentId)}/memories?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    placeholderData: prev => prev,
    enabled: computed(() => toValue(kind) !== 'person' || !!toValue(subject))
  })
}

export function usePeopleQuery(agentId: MaybeRefOrGetter<string>, enabled: MaybeRefOrGetter<boolean> = true) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => [...queryKeys.memories.byAgent(toValue(agentId)), 'people'] as const),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) =>
      api<{ data: RememberedPerson[], meta: { next_cursor: string | null } }>(
        `/agents/${toValue(agentId)}/memories/people${pageParam ? `?cursor=${pageParam}` : ''}`
      ),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    enabled: computed(() => toValue(enabled))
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
      | { type: 'forget-person', subject: string }
    ) => {
      switch (op.type) {
        case 'add': return api<ApiResponse<AgentMemory>>(base(), { method: 'POST', body: { content: op.content, pinned: op.pinned } })
        case 'change': return api<ApiResponse<AgentMemory>>(`${base()}/${op.id}`, { method: 'PATCH', body: { content: op.content, pinned: op.pinned } })
        case 'keep': return api<ApiResponse<AgentMemory>>(`${base()}/${op.id}/keep`, { method: 'POST' })
        case 'delete': return api(`${base()}/${op.id}`, { method: 'DELETE' })
        case 'clear': return api(`${base()}?kind=${op.kind}`, { method: 'DELETE' })
        case 'forget-person': return api(`${base()}/people/${op.subject}`, { method: 'DELETE' })
      }
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.memories.byAgent(toValue(agentId)) })
    }
  })
}
