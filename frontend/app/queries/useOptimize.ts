import type { ApiResponse } from '~/types/api'
import type { Optimization, OptimizePreview } from '~/types/optimize'
import { queryKeys } from '~/queries/keys'

const POLL_MS = 2500
const isActive = (o?: Optimization | null) => o?.status === 'queued' || o?.status === 'running'

export function useOptimizePreviewQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => ['optimize', 'preview', toValue(agentId)]),
    queryFn: () => api<ApiResponse<OptimizePreview>>(`/agents/${toValue(agentId)}/optimize/preview`)
  })
}

export function useOptimizationsQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => ['optimize', 'list', toValue(agentId)]),
    queryFn: () => api<ApiResponse<Optimization[]>>(`/agents/${toValue(agentId)}/optimizations`),
    refetchInterval: q => (q.state.data?.data?.some(isActive) ? POLL_MS : false)
  })
}

export function useOptimizationQuery(agentId: MaybeRefOrGetter<string>, optId: MaybeRefOrGetter<string | null>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => ['optimize', 'detail', toValue(agentId), toValue(optId)]),
    queryFn: () => api<ApiResponse<Optimization>>(`/agents/${toValue(agentId)}/optimizations/${toValue(optId)}`),
    enabled: computed(() => !!toValue(optId)),
    refetchInterval: q => (isActive(q.state.data?.data) ? POLL_MS : false)
  })
}

function invalidateAll(qc: ReturnType<typeof useQueryClient>, agentId: string) {
  qc.invalidateQueries({ queryKey: ['optimize'] })
  qc.invalidateQueries({ queryKey: queryKeys.agents.detail(agentId) })
  qc.invalidateQueries({ queryKey: queryKeys.agentVersions.byAgent(agentId) })
}

export function useStartOptimizationMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<ApiResponse<Optimization>>(`/agents/${toValue(agentId)}/optimizations`, { method: 'POST' }),
    onSuccess: () => invalidateAll(qc, toValue(agentId))
  })
}

export function useApplyOptimizationMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ optId, candidate, prompt }: { optId: string, candidate: number, prompt?: string }) =>
      api<ApiResponse<Optimization & { agent_version: number }>>(
        `/agents/${toValue(agentId)}/optimizations/${optId}/apply`, { method: 'POST', body: { candidate, prompt } }
      ),
    onSuccess: () => invalidateAll(qc, toValue(agentId))
  })
}

export function useDiscardOptimizationMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (optId: string) =>
      api<ApiResponse<Optimization>>(`/agents/${toValue(agentId)}/optimizations/${optId}/discard`, { method: 'POST' }),
    onSuccess: () => invalidateAll(qc, toValue(agentId))
  })
}
