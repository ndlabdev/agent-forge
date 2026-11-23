import type { ApiResponse } from '~/types/api'
import type {
  AgentDraft,
  EvalSuiteOut,
  EvalSuiteCreate,
  EvalRunOut,
  EvalRunDetailOut
} from '~/types/eval'

const RUN_POLL_MS = 2500

export function useEvalSuitesQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => ['evals', 'suites', toValue(agentId)]),
    queryFn: () => api<ApiResponse<EvalSuiteOut[]>>(`/agents/${toValue(agentId)}/eval-suites`)
  })
}

export function useCreateEvalSuiteMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: EvalSuiteCreate) =>
      api<ApiResponse<EvalSuiteOut>>(`/agents/${toValue(agentId)}/eval-suites`, { method: 'POST', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['evals', 'suites', toValue(agentId)] })
  })
}

/** A new suite from the answers people rated up (the agent's Overview › Quality). */
export function useSuiteFromRatedMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () =>
      api<ApiResponse<EvalSuiteOut>>(`/agents/${toValue(agentId)}/eval-suites/from-rated`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['evals', 'suites', toValue(agentId)] })
      qc.invalidateQueries({ queryKey: ['agents', toValue(agentId), 'quality'] })
    }
  })
}

export function useUpdateEvalSuiteMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ suiteId, body }: { suiteId: string, body: Partial<EvalSuiteCreate> }) =>
      api<ApiResponse<EvalSuiteOut>>(`/agents/${toValue(agentId)}/eval-suites/${suiteId}`, { method: 'PATCH', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['evals', 'suites', toValue(agentId)] })
  })
}

/** Turn a run into a test case of a suite (suiteId), or of a new suite (suiteName). */
export function useCaseFromRunMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { run_id: string, suite_id?: string, suite_name?: string }) =>
      api<ApiResponse<EvalSuiteOut>>(`/agents/${toValue(agentId)}/eval-suites/from-run`, { method: 'POST', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['evals', 'suites', toValue(agentId)] })
  })
}

export function useDeleteEvalSuiteMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (suiteId: string) =>
      api(`/agents/${toValue(agentId)}/eval-suites/${suiteId}`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['evals', 'suites', toValue(agentId)] })
  })
}

export function useEvalRunsQuery(agentId: MaybeRefOrGetter<string>, suiteId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => ['evals', 'runs', toValue(agentId), toValue(suiteId)]),
    queryFn: () =>
      api<ApiResponse<EvalRunOut[]>>(`/agents/${toValue(agentId)}/eval-suites/${toValue(suiteId)}/eval-runs`),
    enabled: computed(() => !!toValue(suiteId)),
    refetchInterval: (q) => {
      const runs = q.state.data?.data
      return runs?.some(r => r.status === 'running' || r.status === 'draft') ? RUN_POLL_MS : false
    }
  })
}

export interface EvalEstimate {
  cases: number
  model: string
  credit_per_case: number
  /** Cases run as Deep Research (each reserves the research multiplier). */
  research_cases?: number
  /** Model-judged checks on the platform's keys (at most — reused verdicts are free). */
  judge_credits?: number
  estimated_credits: number
  byok: boolean
  /** An estimate of unsaved settings: those that differ from the agent. */
  draft_fields?: (keyof AgentDraft)[]
}

export function useEvalEstimateQuery(agentId: MaybeRefOrGetter<string>, suiteId: MaybeRefOrGetter<string | null>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => ['evals', 'estimate', toValue(agentId), toValue(suiteId)]),
    queryFn: () =>
      api<ApiResponse<EvalEstimate>>(`/agents/${toValue(agentId)}/eval-suites/${toValue(suiteId)}/estimate`),
    enabled: computed(() => !!toValue(suiteId))
  })
}

/** What testing unsaved settings on a suite would cost (and which of them differ). */
export function useEvalDraftEstimateMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useMutation({
    mutationFn: ({ suiteId, draft }: { suiteId: string, draft: AgentDraft }) =>
      api<ApiResponse<EvalEstimate>>(`/agents/${toValue(agentId)}/eval-suites/${suiteId}/estimate`, {
        method: 'POST',
        body: draft
      })
  })
}

export function useStartEvalRunMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    // No baseline given: the server compares with the latest eval on another
    // version of the agent — or, testing unsaved settings (draft), with the
    // agent as saved.
    mutationFn: ({ suiteId, repeats, draft }: { suiteId: string, repeats?: 1 | 3, draft?: AgentDraft }) =>
      api<ApiResponse<EvalRunOut>>(`/agents/${toValue(agentId)}/eval-suites/${suiteId}/run`, {
        method: 'POST',
        body: { repeats: repeats ?? 1, ...(draft ? { draft } : {}) }
      }),
    onSuccess: (_d, vars) => qc.invalidateQueries({ queryKey: ['evals', 'runs', toValue(agentId), vars.suiteId] })
  })
}

export function useEvalRunDetailQuery(agentId: MaybeRefOrGetter<string>, runId: MaybeRefOrGetter<string | null>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => ['evals', 'run-detail', toValue(runId)]),
    queryFn: () => api<ApiResponse<EvalRunDetailOut>>(`/agents/${toValue(agentId)}/eval-runs/${toValue(runId)}`),
    enabled: computed(() => !!toValue(runId)),
    refetchInterval: (q) => {
      const d = q.state.data?.data
      // A cancelled eval keeps changing until the cases under way are scored.
      const open = d?.status === 'running' || d?.status === 'draft' || (d?.status === 'cancelled' && !d?.completed_at)
      return open ? RUN_POLL_MS : false
    }
  })
}

export function useCancelEvalRunMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (runId: string) =>
      api<ApiResponse<EvalRunOut>>(`/agents/${toValue(agentId)}/eval-runs/${runId}/cancel`, { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['evals'] })
  })
}
