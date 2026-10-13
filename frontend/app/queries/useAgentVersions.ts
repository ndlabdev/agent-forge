import type { AgentOut, AgentVersionSummary, AgentVersionDiff } from '~/types/agent'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useAgentVersionsQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.agentVersions.byAgent(toValue(agentId))),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const params = new URLSearchParams({ limit: '20' })
      if (pageParam) params.set('cursor', pageParam)
      return api<ApiResponse<AgentVersionSummary[]>>(`/agents/${toValue(agentId)}/versions?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined
  })
}

export function useAgentVersionDiffQuery(
  agentId: MaybeRefOrGetter<string>,
  version: MaybeRefOrGetter<number | null>
) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.agentVersions.diff(toValue(agentId), toValue(version) ?? 0)),
    queryFn: () =>
      api<ApiResponse<AgentVersionDiff[]>>(
        `/agents/${toValue(agentId)}/versions/${toValue(version)}/diff`
      ),
    enabled: computed(() => toValue(version) !== null),
    staleTime: 30_000
  })
}

export function useRestoreVersionMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (version: number) =>
      api<ApiResponse<AgentOut> & { left_out?: string[] }>(
        `/agents/${toValue(agentId)}/versions/${version}/restore`,
        { method: 'POST' }
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.detail(toValue(agentId)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.agentVersions.byAgent(toValue(agentId)) })
    }
  })
}
