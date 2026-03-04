import type { WorkflowOut, WorkflowRunOut } from '~/types/workflow'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'
import { keepPreviousData } from '@tanstack/vue-query'

export function useWorkflowsQuery() {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: queryKeys.workflows.all,
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const params = new URLSearchParams({ limit: '20' })
      if (pageParam) params.set('cursor', pageParam)
      return api<ApiResponse<WorkflowOut[]>>(`/workflows?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    placeholderData: keepPreviousData,
    staleTime: 2 * 60_000
  })
}

export function useWorkflowQuery(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.workflows.detail(toValue(id))),
    queryFn: () => api<ApiResponse<WorkflowOut>>(`/workflows/${toValue(id)}`),
    staleTime: 60_000
  })
}

export function useCreateWorkflowMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: { name: string, description?: string, steps: Array<{ step_number: number, agent_id: string, task_template: string, on_error: 'stop' | 'skip' }> }) =>
      api<ApiResponse<WorkflowOut>>('/workflows', { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.workflows.all })
    }
  })
}

export function useUpdateWorkflowMutation(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: Partial<{ name: string, description: string, steps: Array<{ step_number: number, agent_id: string, task_template: string, on_error: 'stop' | 'skip' }>, is_active: boolean }>) =>
      api<ApiResponse<WorkflowOut>>(`/workflows/${toValue(id)}`, { method: 'PUT', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.workflows.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.workflows.detail(toValue(id)) })
    }
  })
}

export function useDeleteWorkflowMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (id: string) =>
      api(`/workflows/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.workflows.all })
    }
  })
}

export function useStartWorkflowRunMutation(workflowId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (input: string) =>
      api<ApiResponse<WorkflowRunOut>>(`/workflows/${toValue(workflowId)}/run`, {
        method: 'POST',
        body: { input }
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.workflows.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.workflows.runs(toValue(workflowId)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.credits.balance })
    }
  })
}

export function useWorkflowRunsQuery(workflowId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.workflows.runs(toValue(workflowId))),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const params = new URLSearchParams({ limit: '20' })
      if (pageParam) params.set('cursor', pageParam)
      return api<ApiResponse<WorkflowRunOut[]>>(`/workflows/${toValue(workflowId)}/runs?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    placeholderData: keepPreviousData,
    staleTime: 2 * 60_000
  })
}

export function useWorkflowRunQuery(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.workflows.runDetail(toValue(id))),
    queryFn: () => api<ApiResponse<WorkflowRunOut>>(`/workflow-runs/${toValue(id)}`),
    refetchInterval: (query) => {
      const run = query.state.data?.data
      if (!run) return false
      if (run.status !== 'pending' && run.status !== 'running') return false
      const elapsed = Date.now() - new Date(run.created_at).getTime()
      if (elapsed > 600_000) return false
      return 2000
    }
  })
}
