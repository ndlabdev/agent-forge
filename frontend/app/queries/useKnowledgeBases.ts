import { keepPreviousData } from '@tanstack/vue-query'
import type {
  KBOut, KBDocumentOut, KBCreate, KBUpdate, AgentKBAssign, KBFilters, KBAgents, KBChunksPage, KBSearchResult
} from '~/types/knowledge-base'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useKnowledgeBasesQuery(
  options: MaybeRef<KBFilters & { enabled?: MaybeRefOrGetter<boolean> }> = {}
) {
  const { api } = useApi()
  const opts = toValue(options)

  return useQuery({
    queryKey: computed(() => queryKeys.knowledgeBases.filtered(toValue(options))),
    queryFn: () => {
      const f = toValue(options)
      const params = new URLSearchParams()
      if (f.search) params.set('search', f.search)
      if (f.sort) params.set('sort', f.sort)
      if (f.order) params.set('order', f.order)
      if (f.has_documents != null) params.set('has_documents', String(f.has_documents))
      const qs = params.toString()
      return api<ApiResponse<KBOut[]>>(`/knowledge-bases${qs ? `?${qs}` : ''}`)
    },
    enabled: opts.enabled != null ? computed(() => toValue(opts.enabled!)) : undefined,
    placeholderData: keepPreviousData
  })
}

export function useKnowledgeBaseQuery(id: MaybeRefOrGetter<string>, enabled?: MaybeRefOrGetter<boolean>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.knowledgeBases.detail(toValue(id))),
    queryFn: () => api<ApiResponse<KBOut>>(`/knowledge-bases/${toValue(id)}`),
    enabled: enabled != null ? computed(() => toValue(enabled)) : undefined
  })
}

export function useKBDocumentsQuery(kbId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()
  // Documents still being processed: when one finishes, the KB's counts
  // (counted by the worker) changed too — the KB and the lists are reloaded.
  let busy = -1

  return useQuery({
    queryKey: computed(() => queryKeys.knowledgeBases.documents(toValue(kbId))),
    queryFn: async () => {
      const res = await api<ApiResponse<KBDocumentOut[]>>(`/knowledge-bases/${toValue(kbId)}/documents`)
      const now = res.data.filter(d => (d.status === 'pending' || d.status === 'processing') && !d.stuck).length
      if (busy > now) {
        // The KB, the lists, an agent's KBs — not the documents themselves (this query).
        queryClient.invalidateQueries({
          predicate: q => q.queryKey[0] === 'knowledge-bases' && q.queryKey[2] !== 'documents'
        })
      }
      busy = now
      return res
    },
    staleTime: 10_000,
    refetchInterval: (query) => {
      // Poll while any document is still processing
      const docs = query.state.data?.data
      if (docs && docs.some(d => (d.status === 'pending' || d.status === 'processing') && !d.stuck)) {
        return 5_000
      }
      return false
    }
  })
}

export function useCreateKBMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: KBCreate) =>
      api<ApiResponse<KBOut>>('/knowledge-bases', { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.all })
    }
  })
}

export function useUpdateKBMutation(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: KBUpdate) =>
      api<ApiResponse<KBOut>>(`/knowledge-bases/${toValue(id)}`, { method: 'PUT', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.detail(toValue(id)) })
    }
  })
}

/** An organization's KB you made: yours again (its agents stop using it). */
export function useMakeKBPersonalMutation(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: () => api<ApiResponse<KBOut>>(`/knowledge-bases/${toValue(id)}/make-personal`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.detail(toValue(id)) })
    }
  })
}

export function useDeleteKBMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    // detach: take it off the agents that use it first (else 409 KB_IN_USE).
    mutationFn: (params: { id: string, detach?: boolean }) =>
      api(`/knowledge-bases/${params.id}${params.detach ? '?detach=true' : ''}`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.all })
    }
  })
}

export function useUploadKBDocumentMutation(kbId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (file: File) => {
      const formData = new FormData()
      formData.append('file', file)
      return api<ApiResponse<KBDocumentOut>>(`/knowledge-bases/${toValue(kbId)}/documents`, {
        method: 'POST',
        body: formData
      })
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.documents(toValue(kbId)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.detail(toValue(kbId)) })
    }
  })
}

export function useDeleteKBDocumentMutation(kbId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (docId: string) =>
      api(`/knowledge-bases/${toValue(kbId)}/documents/${docId}`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.documents(toValue(kbId)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.detail(toValue(kbId)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.all })
    }
  })
}

export function useAgentKBsQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.knowledgeBases.byAgent(toValue(agentId))),
    queryFn: () => api<ApiResponse<KBOut[]>>(`/agents/${toValue(agentId)}/knowledge-bases`)
  })
}

export function useAssignKBsMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: AgentKBAssign) =>
      api<ApiResponse<KBOut[]>>(`/agents/${toValue(agentId)}/knowledge-bases`, {
        method: 'PUT',
        body: data
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.byAgent(toValue(agentId)) })
    }
  })
}

/** The agents that use a KB: by name those you may use, the rest a count. */
export function useKBAgentsQuery(kbId: MaybeRefOrGetter<string>, enabled?: MaybeRefOrGetter<boolean>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.knowledgeBases.agents(toValue(kbId))),
    queryFn: () => api<ApiResponse<KBAgents>>(`/knowledge-bases/${toValue(kbId)}/agents`),
    enabled: enabled != null ? computed(() => toValue(enabled)) : undefined
  })
}

/** Try a search: the passages an agent would get, and what the cutoff left out. */
export function useKBSearchMutation(kbId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useMutation({
    mutationFn: (body: { query: string, top_k?: number }) =>
      api<ApiResponse<KBSearchResult>>(`/knowledge-bases/${toValue(kbId)}/search`, { method: 'POST', body })
  })
}

/** A document's passages, a page at a time (q: only those containing it). */
export function useKBChunksQuery(
  kbId: MaybeRefOrGetter<string>,
  docId: MaybeRefOrGetter<string | null>,
  params: MaybeRefOrGetter<{ offset: number, limit: number, q?: string }>
) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => [...queryKeys.knowledgeBases.documents(toValue(kbId)), toValue(docId), 'chunks', toValue(params)]),
    queryFn: () => {
      const p = toValue(params)
      const qs = new URLSearchParams({ offset: String(p.offset), limit: String(p.limit) })
      if (p.q) qs.set('q', p.q)
      return api<ApiResponse<KBChunksPage>>(`/knowledge-bases/${toValue(kbId)}/documents/${toValue(docId)}/chunks?${qs}`)
    },
    enabled: computed(() => !!toValue(docId)),
    placeholderData: keepPreviousData
  })
}

function invalidateKB(queryClient: ReturnType<typeof useQueryClient>, kbId: string) {
  queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.documents(kbId) })
  queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.detail(kbId) })
  queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.all })
}

/** Read, split and embed it again from its stored file. */
export function useReprocessKBDocumentMutation(kbId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (docId: string) =>
      api<ApiResponse<KBDocumentOut>>(`/knowledge-bases/${toValue(kbId)}/documents/${docId}/reprocess`, { method: 'POST' }),
    onSettled: () => invalidateKB(queryClient, toValue(kbId))
  })
}

/** A new file for the same document (its sources still point at it). */
export function useReplaceKBDocumentMutation(kbId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ docId, file }: { docId: string, file: File }) => {
      const formData = new FormData()
      formData.append('file', file)
      return api<ApiResponse<KBDocumentOut>>(`/knowledge-bases/${toValue(kbId)}/documents/${docId}`, { method: 'PUT', body: formData })
    },
    onSettled: () => invalidateKB(queryClient, toValue(kbId))
  })
}
