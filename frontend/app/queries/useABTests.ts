import type { ABTestOut, ABTestDetailOut, ABTestRunOut, ABTestCreate, TaskAttachmentOut } from '~/types/ab-test'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

// ── List ──────────────────────────────────────────────────

export function useABTestsQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.abTests.all(toValue(agentId))),
    queryFn: () => api<ApiResponse<ABTestOut[]>>(`/agents/${toValue(agentId)}/ab-tests`),
    staleTime: 2 * 60_000,
    enabled: computed(() => !!toValue(agentId))
  })
}

// ── Detail ────────────────────────────────────────────────

export function useABTestDetailQuery(agentId: MaybeRefOrGetter<string>, testId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.abTests.detail(toValue(agentId), toValue(testId))),
    queryFn: () => api<ApiResponse<ABTestDetailOut>>(`/agents/${toValue(agentId)}/ab-tests/${toValue(testId)}`),
    staleTime: 60_000,
    enabled: computed(() => !!toValue(agentId) && !!toValue(testId)),
    refetchInterval: (query) => {
      const status = query.state.data?.data?.status
      // WebSocket handles live updates; poll at 30s as a fallback only
      return status === 'running' ? 30_000 : false
    }
  })
}

// ── Runs ──────────────────────────────────────────────────

export function useABTestRunsQuery(agentId: MaybeRefOrGetter<string>, testId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.abTests.runs(toValue(agentId), toValue(testId))),
    queryFn: () => api<ApiResponse<ABTestRunOut[]>>(`/agents/${toValue(agentId)}/ab-tests/${toValue(testId)}/runs`),
    staleTime: 60_000,
    enabled: computed(() => !!toValue(agentId) && !!toValue(testId))
  })
}

// ── Create ────────────────────────────────────────────────

export function useCreateABTestMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: ABTestCreate) =>
      api<ApiResponse<ABTestOut>>(`/agents/${toValue(agentId)}/ab-tests`, { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.abTests.all(toValue(agentId)) })
    }
  })
}

// ── Upload Task Files ────────────────────────────────────

export function useUploadTaskFilesMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ testId, taskIndex, files }: { testId: string, taskIndex: number, files: File[] }) => {
      const formData = new FormData()
      formData.append('task_index', String(taskIndex))
      for (const file of files) {
        formData.append('files', file)
      }
      return api<ApiResponse<TaskAttachmentOut[]>>(
        `/agents/${toValue(agentId)}/ab-tests/${testId}/upload`,
        { method: 'POST', body: formData }
      )
    },
    onSuccess: (_data, { testId }) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.abTests.detail(toValue(agentId), testId) })
    }
  })
}

// ── Start ─────────────────────────────────────────────────

export function useStartABTestMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (testId: string) =>
      api<ApiResponse<ABTestOut>>(`/agents/${toValue(agentId)}/ab-tests/${testId}/start`, { method: 'POST' }),
    onSuccess: (_data, testId) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.abTests.all(toValue(agentId)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.abTests.detail(toValue(agentId), testId) })
    }
  })
}

// ── Cancel ────────────────────────────────────────────────

export function useCancelABTestMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (testId: string) =>
      api<ApiResponse<ABTestOut>>(`/agents/${toValue(agentId)}/ab-tests/${testId}/cancel`, { method: 'POST' }),
    onSuccess: (_data, testId) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.abTests.all(toValue(agentId)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.abTests.detail(toValue(agentId), testId) })
    }
  })
}

// ── Delete ────────────────────────────────────────────────

export function useDeleteABTestMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (testId: string) =>
      api(`/agents/${toValue(agentId)}/ab-tests/${testId}`, { method: 'DELETE' }),
    onSuccess: (_data, testId) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.abTests.all(toValue(agentId)) })
      queryClient.removeQueries({ queryKey: queryKeys.abTests.detail(toValue(agentId), testId) })
      queryClient.removeQueries({ queryKey: queryKeys.abTests.runs(toValue(agentId), testId) })
    }
  })
}
