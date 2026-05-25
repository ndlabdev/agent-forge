import type {
  PromptTemplate,
  PromptTemplateDetail,
  PromptTemplateCreate,
  PromptTemplateUpdate,
  PromptVersion,
  PromptVersionCreate,
  PromptVersionSummary,
  PromptRenderRequest,
  PromptRenderResult
} from '~/types/prompt'
import type { ApiResponse, MessageResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

interface ListFilters {
  category?: string
  search?: string
}

export function usePromptsQuery(filters: Ref<ListFilters> | ListFilters = {}) {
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
    mutationFn: (id: string) =>
      api<MessageResponse>(`/prompt-templates/${id}`, { method: 'DELETE' }),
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

// ── Render preview ──────────────────────────────────────────

export function useRenderPromptMutation() {
  const { api } = useApi()
  return useMutation({
    mutationFn: ({ id, data }: { id: string, data: PromptRenderRequest }) =>
      api<ApiResponse<PromptRenderResult>>(`/prompt-templates/${id}/render`, { method: 'POST', body: data })
  })
}

// ── Publish / Unpublish ─────────────────────────────────────

export function usePublishPromptMutation() {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, slug }: { id: string, slug?: string | null }) =>
      api<ApiResponse<PromptTemplate>>(`/prompt-templates/${id}/publish`, {
        method: 'POST',
        body: { slug: slug ?? null }
      }),
    onSuccess: (_, { id }) => {
      qc.invalidateQueries({ queryKey: queryKeys.prompts.detail(id) })
      qc.invalidateQueries({ queryKey: queryKeys.prompts.all })
    }
  })
}

export function useUnpublishPromptMutation() {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      api<MessageResponse>(`/prompt-templates/${id}/unpublish`, { method: 'POST' }),
    onSuccess: (_, id) => {
      qc.invalidateQueries({ queryKey: queryKeys.prompts.detail(id) })
      qc.invalidateQueries({ queryKey: queryKeys.prompts.all })
    }
  })
}
