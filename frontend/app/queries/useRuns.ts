import { keepPreviousData } from '@tanstack/vue-query'
import type { ResearchAnswer, ResearchDepth, ResearchOptions, ResearchPlanResponse, RunAttention, RunFeedback, RunGroupDay, RunOut, RunFilters, RunTree } from '~/types/run'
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

/** Whole days: UTC ones as they are (the server reads YYYY-MM-DD so); the
 * viewer's own as the moments they start and end. */
function dayRange(from: string, to: string, local: boolean) {
  if (!local) return { from, to }
  const [y, m, d] = from.split('-').map(Number)
  const [y2, m2, d2] = to.split('-').map(Number)
  return {
    from: new Date(y!, m! - 1, d!).toISOString(),
    to: new Date(new Date(y2!, m2! - 1, d2! + 1).getTime() - 1).toISOString()
  }
}

export function useRunsQuery(filters: MaybeRef<RunFilters> = {}, enabled: MaybeRef<boolean> = true) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.runs.filtered(toValue(filters))),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const f = toValue(filters)
      // A range of days (from Analytics, or the viewer's own from Activity) wins over a preset.
      const { from, to } = f.from && f.to ? dayRange(f.from, f.to, f.days === 'local') : resolveDatePreset(f.datePreset)
      const params = new URLSearchParams({ limit: '20' })
      if (f.agent) params.set('agent_id', f.agent)
      if (f.agent && f.everyone) params.set('everyone', 'true')
      if (f.schedule) params.set('schedule_id', f.schedule)
      if (f.batch) params.set('batch_id', f.batch)
      if (f.session) params.set('session_id', f.session)
      if (f.status) params.set('status', f.status)
      if (f.q?.trim()) params.set('q', f.q.trim())
      if (f.source) params.set('source', f.source)
      if (f.model) params.set('model', f.model)
      if (f.reason) params.set('reason', f.reason)
      if (from) params.set('date_from', from)
      if (to) params.set('date_to', to)
      if (pageParam) params.set('cursor', pageParam)
      return api<ApiResponse<RunOut[]>>(`/runs?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    enabled: computed(() => toValue(enabled)),
    placeholderData: keepPreviousData,
    // Runs still going on the page: keep them current (docs/RUNS_UI_PLAN.md R3).
    refetchInterval: query => query.state.data?.pages.some(p => p.data.some(r => ACTIVE_RUN.has(r.status))) ? 5000 : false
  })
}

const ACTIVE_RUN = new Set(['pending', 'running', 'waiting_approval'])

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

// Stop a run (POST /runs/{id}/cancel): one that hasn't started or waits for an
// approval stops at once (200, its credits back); a running one after the step
// it is on (202).
export function useCancelRunMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (runId: string) =>
      api<ApiResponse<{ id: string, status: string }>>(`/runs/${runId}/cancel`, { method: 'POST' }),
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

/** The runs page by piece of work: a few of the viewer's days a page (backend api/v1/run_groups.py). */
export function useRunGroupsQuery(filters: MaybeRef<Pick<RunFilters, 'agent' | 'q'>>, enabled: MaybeRef<boolean> = true) {
  const { api } = useApi()
  const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
  return useInfiniteQuery({
    queryKey: computed(() => ['runs', 'groups', tz, toValue(filters).agent ?? '', toValue(filters).q ?? ''] as const),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const f = toValue(filters)
      const params = new URLSearchParams({ tz })
      if (f.agent) params.set('agent_id', f.agent)
      if (f.q?.trim()) params.set('q', f.q.trim())
      if (pageParam) params.set('before', pageParam)
      return api<{ data: RunGroupDay[], meta: { next_before: string | null } }>(`/runs/groups?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: last => last.meta.next_before ?? undefined,
    enabled: computed(() => toValue(enabled)),
    placeholderData: keepPreviousData,
    // While something on it is under way, look again now and then.
    refetchInterval: query => query.state.data?.pages.some(p => p.data.some(d => d.groups.some(g => g.running || g.waiting))) ? 10_000 : false
  })
}

/** What needs the viewer: approvals, failing schedules, what is running. */
export function useRunAttentionQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: ['runs', 'attention'] as const,
    queryFn: () => api<ApiResponse<RunAttention>>('/runs/attention').then(r => r.data),
    refetchInterval: 30_000
  })
}

/** The first few runs of one line of the runs page, when it is opened. */
export function useRunGroupRunsQuery(group: MaybeRef<{ kind: string, ref: string, first_at: string, last_at: string } | null>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => ['runs', 'group', toValue(group)?.kind, toValue(group)?.ref, toValue(group)?.first_at] as const),
    queryFn: () => {
      const g = toValue(group)!
      const key = g.kind === 'list' ? 'batch_id' : g.kind === 'chat' ? 'session_id' : 'schedule_id'
      const params = new URLSearchParams({ limit: '5', [key]: g.ref, date_from: g.first_at, date_to: g.last_at })
      return api<ApiResponse<RunOut[]> & { meta?: { total?: number } }>(`/runs?${params}`)
    },
    enabled: computed(() => !!toValue(group))
  })
}
