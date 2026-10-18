import type { ResearchDepth } from '~/types/run'
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import type { ApiResponse } from '~/types/api'
import type { ChatMessage, ChatSendResponse, ChatSession, ChatSessionDetail } from '~/types/chat'
import { queryKeys } from '~/queries/keys'

interface CursorResponse<T> extends ApiResponse<T> {
  next_cursor?: string | null
  next_before_sequence?: number | null
}

/** Your chats with the agent — or, *everyone* on an agent you manage, everyone's. */
export function useChatSessionsQuery(agentId: MaybeRefOrGetter<string>, everyone: MaybeRefOrGetter<boolean> = false) {
  const { api } = useApi()
  return useInfiniteQuery({
    queryKey: computed(() => [...queryKeys.chat.sessions(toValue(agentId)), toValue(everyone) ? 'everyone' : 'mine']),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const params = new URLSearchParams({ limit: '20' })
      if (pageParam) params.set('cursor', pageParam)
      if (toValue(everyone)) params.set('everyone', 'true')
      return api<CursorResponse<ChatSession[]>>(`/agents/${toValue(agentId)}/chat/sessions?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.next_cursor ?? undefined,
    enabled: computed(() => !!toValue(agentId))
  })
}

export function useChatSessionQuery(sessionId: MaybeRefOrGetter<string | null | undefined>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.chat.session(toValue(sessionId) ?? '')),
    queryFn: () => api<ApiResponse<ChatSessionDetail>>(`/chat/sessions/${toValue(sessionId)}`),
    enabled: computed(() => !!toValue(sessionId))
  })
}

export function useCreateChatSessionMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const qc = useQueryClient()

  return useMutation({
    mutationFn: (body: { title?: string }) =>
      api<ApiResponse<ChatSession>>(`/agents/${toValue(agentId)}/chat/sessions`, {
        method: 'POST',
        body
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.chat.sessions(toValue(agentId)) })
    }
  })
}

export function useUpdateChatSessionMutation() {
  const { api } = useApi()
  const qc = useQueryClient()

  return useMutation({
    mutationFn: ({ sessionId, title }: { sessionId: string, title: string }) =>
      api<ApiResponse<ChatSession>>(`/chat/sessions/${sessionId}`, {
        method: 'PATCH',
        body: { title }
      }),
    onSuccess: (_data, vars) => {
      qc.invalidateQueries({ queryKey: queryKeys.chat.session(vars.sessionId) })
      qc.invalidateQueries({ queryKey: queryKeys.chat.all })
    }
  })
}

export function useDeleteChatSessionMutation() {
  const { api } = useApi()
  const qc = useQueryClient()

  return useMutation({
    mutationFn: (sessionId: string) =>
      api<ApiResponse<{ id: string }>>(`/chat/sessions/${sessionId}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.chat.all })
    }
  })
}

export function useSendMessageMutation(sessionId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const qc = useQueryClient()

  return useMutation({
    mutationFn: ({ content, files, attachments_run_id, research }: {
      content: string
      files?: File[]
      attachments_run_id?: string
      /** Answer this turn with a Deep Research report (JSON only — no files). */
      research?: { depth: ResearchDepth, include_kb: boolean }
    }) => {
      // Multipart when files attached — otherwise JSON
      if (files?.length) {
        const formData = new FormData()
        formData.append('content', content)
        for (const f of files) formData.append('files', f)
        return api<ApiResponse<ChatSendResponse>>(`/chat/sessions/${toValue(sessionId)}/messages/upload`, {
          method: 'POST',
          body: formData
        })
      }
      return api<ApiResponse<ChatSendResponse>>(`/chat/sessions/${toValue(sessionId)}/messages`, {
        method: 'POST',
        body: research ? { content, research } : { content, attachments_run_id }
      })
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.chat.session(toValue(sessionId)) })
      qc.invalidateQueries({ queryKey: queryKeys.chat.all })
    }
  })
}

export function useChatMessagesQuery(sessionId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.chat.messages(toValue(sessionId))),
    queryFn: ({ pageParam }: { pageParam: number | undefined }) => {
      const params = new URLSearchParams({ limit: '50' })
      if (pageParam) params.set('before_sequence', String(pageParam))
      return api<CursorResponse<ChatMessage[]>>(`/chat/sessions/${toValue(sessionId)}/messages?${params}`)
    },
    initialPageParam: undefined as number | undefined,
    getNextPageParam: lastPage => lastPage.next_before_sequence ?? undefined,
    enabled: computed(() => !!toValue(sessionId))
  })
}
