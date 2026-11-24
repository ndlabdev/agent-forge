import type { BatchItemStatus, BatchRun, BatchRunCreate, BatchRunEstimate, BatchRunItem } from '~/types/batch-run'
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
    queryFn: () => api<ApiResponse<BatchRun>>(`/batch-runs/${batchId()}`),
    enabled: computed(() => !!batchId()),
    staleTime: 5_000
  })
}

export function useEstimateBatchMutation(agentId: () => string) {
  const { api } = useApi()
  return useMutation({
    // Pricing a batch only needs how many tasks it has.
    mutationFn: (count: number) =>
      api<ApiResponse<BatchRunEstimate>>(`/agents/${agentId()}/batch-runs/estimate`, { method: 'POST', body: { count } })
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

/** The tasks of a batch, a page at a time, optionally only those in one state. */
export function useBatchItemsQuery(batchId: () => string, status: () => BatchItemStatus | 'empty' | '') {
  const { api } = useApi()
  return useInfiniteQuery({
    queryKey: computed(() => [...queryKeys.batchRuns.detail(batchId()), 'items', status()] as const),
    queryFn: ({ pageParam }: { pageParam: number }) => {
      const params = new URLSearchParams({ limit: '50', after: String(pageParam) })
      if (status()) params.set('status', status())
      return api<{ data: BatchRunItem[], meta: { next_after: number | null } }>(`/batch-runs/${batchId()}/items?${params}`)
    },
    initialPageParam: -1,
    getNextPageParam: lastPage => lastPage.meta.next_after ?? undefined,
    enabled: computed(() => !!batchId()),
    staleTime: 5_000
  })
}

/** Resume a stopped batch, run its failed tasks again, or delete it. */
export function useBatchActionMutation(agentId: () => string) {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ batchId, action }: { batchId: string, action: 'resume' | 'retry' | 'delete' }): Promise<unknown> =>
      action === 'delete'
        ? api<null>(`/batch-runs/${batchId}`, { method: 'DELETE' })
        : api<ApiResponse<BatchRun>>(`/batch-runs/${batchId}/${action}`, { method: 'POST' }),
    onSuccess: (_data, { batchId, action }) => {
      // A deleted batch is gone: asking for it again would only fetch a 404.
      if (action === 'delete') queryClient.removeQueries({ queryKey: queryKeys.batchRuns.detail(batchId) })
      else queryClient.invalidateQueries({ queryKey: queryKeys.batchRuns.detail(batchId) })
      queryClient.invalidateQueries({ queryKey: queryKeys.batchRuns.byAgent(agentId()) })
    }
  })
}

/** Download the results of a batch as a file the server writes (CSV or JSON). */
export function useExportBatch() {
  const config = useRuntimeConfig()
  const { ensureToken } = useApi()

  async function exportBatch(batchId: string, format: 'csv' | 'json') {
    const token = await ensureToken()
    const blob = await $fetch<Blob>(`/batch-runs/${batchId}/export?format=${format}`, {
      baseURL: config.public.apiBase,
      headers: { Authorization: `Bearer ${token}` },
      responseType: 'blob'
    })
    downloadBlob(blob, `batch-${batchId.slice(0, 8)}.${format}`)
  }

  return { exportBatch }
}
