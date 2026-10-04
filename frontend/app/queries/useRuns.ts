import { keepPreviousData } from '@tanstack/vue-query'
import type { ResearchAnswer, ResearchDepth, ResearchOptions, ResearchPlanResponse, RunFeedback, RunOut, RunFilters, SandboxRunOut, SandboxRemaining, RunTree } from '~/types/run'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

function resolveDatePreset(preset?: string) {
  if (!preset) return { from: undefined, to: undefined }
  const now = new Date()
  switch (preset) {
    case 'today':
      return { from: new Date(now.getFullYear(), now.getMonth(), now.getDate()).toISOString(), to: undefined }
    case '7d':
      return { from: new Date(now.getTime() - 7 * 86400000).toISOString(), to: undefined }
    case '30d':
      return { from: new Date(now.getTime() - 30 * 86400000).toISOString(), to: undefined }
    default:
      return { from: undefined, to: undefined }
  }
}

export function useRunsQuery(filters: MaybeRef<RunFilters> = {}) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.runs.filtered(toValue(filters))),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const f = toValue(filters)
      const { from, to } = resolveDatePreset(f.datePreset)
      const params = new URLSearchParams({ limit: '20' })
      if (f.agent) params.set('agent_id', f.agent)
      if (f.status) params.set('status', f.status)
      if (f.model) params.set('model', f.model)
      if (from) params.set('date_from', from)
      if (to) params.set('date_to', to)
      if (pageParam) params.set('cursor', pageParam)
      return api<ApiResponse<RunOut[]>>(`/runs?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    placeholderData: keepPreviousData
  })
}

const RUN_POLL_TIMEOUT_MS = 150_000 // 2.5 minutes (backend timeout 120s + buffer)

export function useRunQuery(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.runs.detail(toValue(id))),
    queryFn: () => api<ApiResponse<RunOut>>(`/runs/${toValue(id)}`),
    refetchInterval: (query) => {
      const run = query.state.data?.data
      if (!run) return false
      if (run.status !== 'pending' && run.status !== 'running') return false

      // Stop polling if run has been active too long
      const elapsed = Date.now() - new Date(run.created_at).getTime()
      if (elapsed > RUN_POLL_TIMEOUT_MS) return false

      return 2000
    }
  })
}

export function useRunTreeQuery(
  id: MaybeRefOrGetter<string>,
  live?: MaybeRefOrGetter<boolean>
) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => [...queryKeys.runs.detail(toValue(id)), 'tree']),
    queryFn: () => api<ApiResponse<RunTree>>(`/runs/${toValue(id)}/tree`),
    // While the run is live, poll so the tree fills in as children complete.
    refetchInterval: () => (toValue(live) ? 3000 : false)
  })
}

export function useExportRun() {
  const config = useRuntimeConfig()
  const { ensureToken } = useApi()

  async function exportRun(runId: string, format: 'markdown' | 'json' | 'pdf') {
    const token = await ensureToken()
    const blob = await $fetch<Blob>(`/runs/${runId}/export?format=${format}`, {
      baseURL: config.public.apiBase,
      headers: { Authorization: `Bearer ${token}` },
      responseType: 'blob'
    })
    const ext = format === 'markdown' ? 'md' : format
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `run-${runId.slice(0, 8)}.${ext}`
    a.click()
    URL.revokeObjectURL(url)
  }

  return { exportRun }
}

export function useUpdateRatingMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (params: { runId: string, rating: number | null, feedback?: RunFeedback | null }) =>
      api<ApiResponse<RunOut>>(`/runs/${params.runId}/rating`, {
        method: 'PATCH',
        body: { rating: params.rating, feedback: params.feedback ?? null }
      }),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.runs.detail(variables.runId) })
      queryClient.invalidateQueries({ queryKey: queryKeys.runs.all })
    }
  })
}

/** Draft a Deep Research plan to review — no run, no credits held. */
export function usePlanResearchMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useMutation({
    mutationFn: (body: { task: string, depth: ResearchDepth, answers?: ResearchAnswer[] }) =>
      api<ApiResponse<ResearchPlanResponse>>(`/agents/${toValue(agentId)}/research/plan`, { method: 'POST', body })
  })
}

export function useStartRunMutation(agentId: MaybeRefOrGetter<string>) {
  const { api, ensureToken } = useApi()
  const queryClient = useQueryClient()
  const config = useRuntimeConfig()

  return useMutation({
    mutationFn: async ({ task, files, debug, research }: {
      task: string
      files?: File[]
      debug?: boolean
      /** Deep Research run (JSON endpoint only — research doesn't take uploads). */
      research?: ResearchOptions
    }) => {
      if (files?.length) {
        const formData = new FormData()
        formData.append('task', task)
        if (debug) formData.append('debug', 'true')
        for (const f of files) {
          formData.append('files', f)
        }

        const token = await ensureToken()
        return $fetch<ApiResponse<RunOut>>(
          `/agents/${toValue(agentId)}/run/upload`,
          {
            baseURL: config.public.apiBase,
            method: 'POST',
            body: formData,
            headers: { Authorization: `Bearer ${token}` }
          }
        )
      }

      return api<ApiResponse<RunOut>>(`/agents/${toValue(agentId)}/run`, {
        method: 'POST',
        body: research
          ? { task, debug: debug ?? false, mode: 'research', research }
          : { task, debug: debug ?? false }
      })
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.runs.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.credits.balance })
    }
  })
}

export function useRerunMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (runId: string) =>
      api<ApiResponse<RunOut>>(`/runs/${runId}/rerun`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.runs.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.credits.balance })
    }
  })
}

export function useStartSandboxMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (body: { task: string, system_prompt_override?: string, tools_override?: string[] }) =>
      api<ApiResponse<SandboxRunOut>>(`/agents/${toValue(agentId)}/sandbox`, {
        method: 'POST',
        body
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.sandbox.remaining(toValue(agentId)) })
    }
  })
}

export function useSandboxRemainingQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.sandbox.remaining(toValue(agentId))),
    queryFn: () => api<ApiResponse<SandboxRemaining>>(`/agents/${toValue(agentId)}/sandbox/remaining`),
    staleTime: 30_000
  })
}
