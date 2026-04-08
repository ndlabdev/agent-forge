import type { BatchRun, BatchRunDetail, BatchRunCreate, BatchRunEstimate } from '~/types/batch-run'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useBatchRunsQuery(agentId: () => string) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.batchRuns.byAgent(agentId())),
    queryFn: () => api<ApiResponse<BatchRun[]>>(`/batch-runs?agent_id=${agentId()}`),
    staleTime: 2 * 60_000
  })
}

export function useBatchRunDetailQuery(batchId: () => string) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.batchRuns.detail(batchId())),
    queryFn: () => api<ApiResponse<BatchRunDetail>>(`/batch-runs/${batchId()}`),
    enabled: computed(() => !!batchId()),
    staleTime: 5_000
  })
}

export function useEstimateBatchMutation(agentId: () => string) {
  const { api } = useApi()
  return useMutation({
    mutationFn: (data: BatchRunCreate) =>
      api<ApiResponse<BatchRunEstimate>>(`/agents/${agentId()}/batch-runs/estimate`, { method: 'POST', body: data })
  })
}

export function useCreateBatchRunMutation(agentId: () => string) {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (data: BatchRunCreate) =>
      api<ApiResponse<BatchRun>>(`/agents/${agentId()}/batch-runs`, { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.batchRuns.byAgent(agentId()) })
    }
  })
}

export function useCancelBatchRunMutation(agentId: () => string) {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (batchId: string) =>
      api<ApiResponse<BatchRun>>(`/batch-runs/${batchId}/cancel`, { method: 'POST' }),
    onSuccess: (_data, batchId) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.batchRuns.detail(batchId) })
      queryClient.invalidateQueries({ queryKey: queryKeys.batchRuns.byAgent(agentId()) })
    }
  })
}
