import type {
  PromptTemplate,
  PromptTemplateDetail,
  PromptTemplateCreate,
  PromptTemplateUpdate,
  PromptVersion,
  PromptVersionCreate,
  PromptVersionSummary,
  PromptRelease,
  PromptTestResult,
  PromptTestStarted,
  PromptUsage,
  PromptRenderRequest,
  PromptRenderResult
} from '~/types/prompt'
import type { ApiResponse, MessageResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export interface PromptListFilters {
  category?: string
  search?: string
  /** mine: your personal prompts; org: your organization's. */
  scope?: 'all' | 'mine' | 'org'
  sort?: 'updated' | 'used' | 'name'
}

export function usePromptsQuery(filters: Ref<PromptListFilters> | PromptListFilters = {}) {
  const { api } = useApi()
  const reactiveFilters = isRef(filters) ? filters : ref(filters)
  return useQuery({
    queryKey: computed(() => queryKeys.prompts.filtered(reactiveFilters.value)),
    queryFn: () => api<ApiResponse<PromptTemplate[]>>('/prompt-templates', {
      query: reactiveFilters.value
    })
  })
}

export function usePromptQuery(id: Ref<string | undefined> | string) {
  const { api } = useApi()
  const idRef = isRef(id) ? id : ref(id)
  return useQuery({
    queryKey: computed(() => queryKeys.prompts.detail(idRef.value || '')),
    queryFn: () => api<ApiResponse<PromptTemplateDetail>>(`/prompt-templates/${idRef.value}`),
    enabled: computed(() => !!idRef.value)
  })
}

export function useCreatePromptMutation() {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: PromptTemplateCreate) =>
      api<ApiResponse<PromptTemplateDetail>>('/prompt-templates', { method: 'POST', body: data }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.prompts.all })
    }
  })
}

export function useUpdatePromptMutation() {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, data }: { id: string, data: PromptTemplateUpdate }) =>
      api<ApiResponse<PromptTemplate>>(`/prompt-templates/${id}`, { method: 'PATCH', body: data }),
    onSuccess: (_, { id }) => {
      qc.invalidateQueries({ queryKey: queryKeys.prompts.all })
      qc.invalidateQueries({ queryKey: queryKeys.prompts.detail(id) })
    }
  })
}

export function useDeletePromptMutation() {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    // detach: agents that use it get its text as their own instructions first
    // (without it, a prompt in use is refused: 409 PROMPT_IN_USE).
    mutationFn: ({ id, detach = false }: { id: string, detach?: boolean }) =>
      api<MessageResponse>(`/prompt-templates/${id}`, { method: 'DELETE', query: detach ? { detach: true } : {} }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.prompts.all })
    }
  })
}

// ── Versions ────────────────────────────────────────────────

export function usePromptVersionsQuery(id: Ref<string | undefined> | string) {
  const { api } = useApi()
  const idRef = isRef(id) ? id : ref(id)
  return useQuery({
    queryKey: computed(() => queryKeys.prompts.versions(idRef.value || '')),
    queryFn: () => api<ApiResponse<PromptVersionSummary[]>>(`/prompt-templates/${idRef.value}/versions`),
    enabled: computed(() => !!idRef.value)
  })
}

export function useCreatePromptVersionMutation() {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, data }: { id: string, data: PromptVersionCreate }) =>
      api<ApiResponse<PromptVersion>>(`/prompt-templates/${id}/versions`, { method: 'POST', body: data }),
    onSuccess: (_, { id }) => {
      qc.invalidateQueries({ queryKey: queryKeys.prompts.detail(id) })
      qc.invalidateQueries({ queryKey: queryKeys.prompts.versions(id) })
    }
  })
}

/** Make a version live — an earlier one: roll back. */
export function useReleasePromptVersionMutation() {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    // force: release even if agents that follow it would stop (409 RELEASE_WOULD_STOP_AGENTS without it).
    mutationFn: ({ id, version, force = false }: { id: string, version: number, force?: boolean }) =>
      api<ApiResponse<PromptRelease>>(`/prompt-templates/${id}/versions/${version}/release`, {
        method: 'POST', query: force ? { force: true } : {}
      }),
    onSuccess: (_, { id }) => {
      qc.invalidateQueries({ queryKey: queryKeys.prompts.all })
      qc.invalidateQueries({ queryKey: queryKeys.prompts.detail(id) })
      qc.invalidateQueries({ queryKey: queryKeys.prompts.versions(id) })
    }
  })
}

/** Discard a draft (a released version is kept). */
export function useDiscardDraftMutation() {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, version }: { id: string, version: number }) =>
      api<MessageResponse>(`/prompt-templates/${id}/versions/${version}`, { method: 'DELETE' }),
    onSuccess: (_, { id }) => {
      qc.invalidateQueries({ queryKey: queryKeys.prompts.all })
      qc.invalidateQueries({ queryKey: queryKeys.prompts.versions(id) })
    }
  })
}

/** One version's text and variables (Open, Compare). */
export function usePromptVersionQuery(id: Ref<string | undefined> | string, version: Ref<number | null | undefined>) {
  const { api } = useApi()
  const idRef = isRef(id) ? id : ref(id)
  return useQuery({
    queryKey: computed(() => [...queryKeys.prompts.versions(idRef.value || ''), version.value ?? 0]),
    queryFn: () => api<ApiResponse<PromptVersion>>(`/prompt-templates/${idRef.value}/versions/${version.value}`),
    enabled: computed(() => !!idRef.value && !!version.value),
    staleTime: Infinity // a version never changes
  })
}

/** Agents that use it (those you may use), and its runs by version. */
export function usePromptUsageQuery(id: Ref<string | undefined> | string) {
  const { api } = useApi()
  const idRef = isRef(id) ? id : ref(id)
  return useQuery({
    queryKey: computed(() => [...queryKeys.prompts.detail(idRef.value || ''), 'usage']),
    queryFn: () => api<ApiResponse<PromptUsage>>(`/prompt-templates/${idRef.value}/usage`),
    enabled: computed(() => !!idRef.value)
  })
}

/** The latest test of a version, per agent — asked again while one runs. */
export function usePromptVersionTestsQuery(id: Ref<string | undefined> | string, version: Ref<number | null | undefined>) {
  const { api } = useApi()
  const idRef = isRef(id) ? id : ref(id)
  return useQuery({
    queryKey: computed(() => [...queryKeys.prompts.versions(idRef.value || ''), version.value ?? 0, 'tests']),
    queryFn: () => api<ApiResponse<PromptTestResult[]>>(`/prompt-templates/${idRef.value}/versions/${version.value}/tests`),
    enabled: computed(() => !!idRef.value && !!version.value),
    refetchInterval: query => (query.state.data?.data ?? []).some(t => t.result && ['draft', 'running'].includes(t.result.status)) ? 5000 : false
  })
}

/** Run the tests of every following agent you manage with this version. */
export function useTestPromptVersionMutation() {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, version }: { id: string, version: number }) =>
      api<ApiResponse<PromptTestStarted[]>>(`/prompt-templates/${id}/versions/${version}/test`, { method: 'POST' }),
    onSuccess: (_, { id, version }) => {
      qc.invalidateQueries({ queryKey: [...queryKeys.prompts.versions(id), version, 'tests'] })
    }
  })
}

// ── Render preview ──────────────────────────────────────────

export function useRenderPromptMutation() {
  const { api } = useApi()
  return useMutation({
    mutationFn: ({ id, data }: { id: string, data: PromptRenderRequest }) =>
      api<ApiResponse<PromptRenderResult>>(`/prompt-templates/${id}/render`, { method: 'POST', body: data })
  })
}
