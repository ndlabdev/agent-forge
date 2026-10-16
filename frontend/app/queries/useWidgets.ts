import type { Widget, WidgetConversation, WidgetCreate, WidgetUpdate } from '~/types/widget'
import { useInfiniteQuery } from '@tanstack/vue-query'
import type { ApiResponse, MessageResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useWidgetQuery(agentId: () => string) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.widgets.byAgent(agentId())),
    queryFn: () => api<ApiResponse<Widget | null>>(`/agents/${agentId()}/widget`)
  })
}

export function useCreateWidgetMutation(agentId: () => string) {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (data: WidgetCreate) =>
      api<ApiResponse<Widget>>(`/agents/${agentId()}/widget`, { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.widgets.byAgent(agentId()) })
    }
  })
}

export function useUpdateWidgetMutation(agentId: () => string) {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (data: WidgetUpdate) =>
      api<ApiResponse<Widget>>(`/agents/${agentId()}/widget`, { method: 'PATCH', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.widgets.byAgent(agentId()) })
    }
  })
}

export function useDeleteWidgetMutation(agentId: () => string) {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () =>
      api<MessageResponse>(`/agents/${agentId()}/widget`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.widgets.byAgent(agentId()) })
    }
  })
}

export function useRegenerateWidgetKeyMutation(agentId: () => string) {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () =>
      api<ApiResponse<Widget>>(`/agents/${agentId()}/widget/regenerate-key`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.widgets.byAgent(agentId()) })
    }
  })
}

export function useWidgetConversationsQuery(agentId: () => string) {
  const { api } = useApi()
  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.widgets.conversations(agentId())),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const params = new URLSearchParams({ limit: '20' })
      if (pageParam) params.set('before', pageParam)
      return api<ApiResponse<WidgetConversation[]> & { next_before: string | null }>(
        `/agents/${agentId()}/widget/conversations?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.next_before ?? undefined
  })
}
