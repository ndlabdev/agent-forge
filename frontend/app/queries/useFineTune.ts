import { keepPreviousData } from '@tanstack/vue-query'
import type {
  DatasetOut, DatasetCreate, DatasetUpdate, DatasetRunOut, DatasetRunAddResult,
  FineTuneJobOut, FineTuneJobCreate, RatedRunItem
} from '~/types/fine-tune'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

// ── Datasets ─────────────────────────────────────────────────

export function useDatasetsQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.fineTune.datasets(toValue(agentId))),
    queryFn: () => api<ApiResponse<DatasetOut[]>>(`/agents/${toValue(agentId)}/fine-tune/datasets`),
    staleTime: 2 * 60_000
  })
}

export function useDatasetDetailQuery(agentId: MaybeRefOrGetter<string>, datasetId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.fineTune.datasetDetail(toValue(agentId), toValue(datasetId))),
    queryFn: () => api<ApiResponse<DatasetOut>>(`/agents/${toValue(agentId)}/fine-tune/datasets/${toValue(datasetId)}`),
    staleTime: 60_000,
    enabled: computed(() => !!toValue(datasetId))
  })
}

export function useDatasetRunsQuery(agentId: MaybeRefOrGetter<string>, datasetId: MaybeRefOrGetter<string | undefined>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.fineTune.datasetRuns(toValue(agentId), toValue(datasetId) ?? '')),
    queryFn: () => api<ApiResponse<DatasetRunOut[]>>(`/agents/${toValue(agentId)}/fine-tune/datasets/${toValue(datasetId)}/runs`),
    staleTime: 60_000,
    enabled: computed(() => !!toValue(datasetId))
  })
}

export function useCreateDatasetMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: DatasetCreate) =>
      api<ApiResponse<DatasetOut>>(`/agents/${toValue(agentId)}/fine-tune/datasets`, { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.fineTune.datasets(toValue(agentId)) })
    }
  })
}

export function useUpdateDatasetMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (params: { datasetId: string, data: DatasetUpdate }) =>
      api<ApiResponse<DatasetOut>>(`/agents/${toValue(agentId)}/fine-tune/datasets/${params.datasetId}`, { method: 'PATCH', body: params.data }),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.fineTune.datasets(toValue(agentId)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.fineTune.datasetDetail(toValue(agentId), variables.datasetId) })
    }
  })
}

export function useDeleteDatasetMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (datasetId: string) =>
      api(`/agents/${toValue(agentId)}/fine-tune/datasets/${datasetId}`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.fineTune.datasets(toValue(agentId)) })
    }
  })
}

// ── Dataset Runs ──────────────────────────────────────────────

export function useAddRunsToDatasetMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (params: { datasetId: string, runIds: string[] }) =>
      api<ApiResponse<DatasetRunAddResult>>(`/agents/${toValue(agentId)}/fine-tune/datasets/${params.datasetId}/runs`, {
        method: 'POST',
        body: { run_ids: params.runIds }
      }),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.fineTune.datasets(toValue(agentId)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.fineTune.datasetRuns(toValue(agentId), variables.datasetId) })
      queryClient.invalidateQueries({ queryKey: queryKeys.fineTune.ratedRuns(toValue(agentId)) })
    }
  })
}

export function useRemoveRunFromDatasetMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (params: { datasetId: string, runId: string }) =>
      api(`/agents/${toValue(agentId)}/fine-tune/datasets/${params.datasetId}/runs/${params.runId}`, { method: 'DELETE' }),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.fineTune.datasets(toValue(agentId)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.fineTune.datasetRuns(toValue(agentId), variables.datasetId) })
    }
  })
}

// ── Rated Runs ───────────────────────────────────────────────

export function useRatedRunsQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.fineTune.ratedRuns(toValue(agentId))),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const params = new URLSearchParams({ limit: '20' })
      if (pageParam) params.set('cursor', pageParam)
      return api<ApiResponse<RatedRunItem[]>>(`/agents/${toValue(agentId)}/fine-tune/rated-runs?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    placeholderData: keepPreviousData,
    staleTime: 2 * 60_000
  })
}

// ── Jobs ─────────────────────────────────────────────────────

export function useFineTuneJobsQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.fineTune.jobs(toValue(agentId))),
    queryFn: () => api<ApiResponse<FineTuneJobOut[]>>(`/agents/${toValue(agentId)}/fine-tune/jobs`),
    staleTime: 2 * 60_000
  })
}

export function useCreateFineTuneJobMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: FineTuneJobCreate) =>
      api<ApiResponse<FineTuneJobOut>>(`/agents/${toValue(agentId)}/fine-tune/jobs`, { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.fineTune.jobs(toValue(agentId)) })
    }
  })
}

export function useCancelFineTuneJobMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (jobId: string) =>
      api<ApiResponse<FineTuneJobOut>>(`/agents/${toValue(agentId)}/fine-tune/jobs/${jobId}/cancel`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.fineTune.jobs(toValue(agentId)) })
    }
  })
}

export function useApplyFineTunedModelMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (jobId: string) =>
      api(`/agents/${toValue(agentId)}/fine-tune/jobs/${jobId}/apply`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.detail(toValue(agentId)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.fineTune.jobs(toValue(agentId)) })
    }
  })
}
