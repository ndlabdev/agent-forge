import type { Widget, WidgetCreate, WidgetUpdate } from '~/types/widget'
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
