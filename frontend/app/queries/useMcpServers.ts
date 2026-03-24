import { keepPreviousData } from '@tanstack/vue-query'
import type { McpServerOut, McpServerDetailOut, McpServerCreate, McpServerUpdate, McpServerToolOut, McpDiscoverResponse, McpTestResponse } from '~/types/mcp-server'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useMcpServersQuery(filters: MaybeRef<{ search?: string }> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.mcpServers.filtered(toValue(filters))),
    queryFn: () => {
      const f = toValue(filters)
      const params = new URLSearchParams()
      if (f.search) params.set('search', f.search)
      const qs = params.toString()
      return api<ApiResponse<McpServerOut[]>>(`/mcp-servers${qs ? `?${qs}` : ''}`)
    },
    placeholderData: keepPreviousData
  })
}

export function useMcpServerQuery(id: MaybeRefOrGetter<string>, enabled?: MaybeRefOrGetter<boolean>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.mcpServers.detail(toValue(id))),
    queryFn: () => api<ApiResponse<McpServerDetailOut & { tools: McpServerToolOut[] }>>(`/mcp-servers/${toValue(id)}`),
    enabled: enabled != null ? computed(() => toValue(enabled)) : undefined
  })
}

export function useCreateMcpServerMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: McpServerCreate) =>
      api<ApiResponse<McpServerOut>>('/mcp-servers', { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.mcpServers.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.tools.active })
    }
  })
}

export function useUpdateMcpServerMutation(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: McpServerUpdate) =>
      api<ApiResponse<McpServerOut>>(`/mcp-servers/${toValue(id)}`, { method: 'PATCH', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.mcpServers.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.mcpServers.detail(toValue(id)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.tools.active })
    }
  })
}

export function useDeleteMcpServerMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (id: string) =>
      api(`/mcp-servers/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.mcpServers.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.tools.active })
    }
  })
}

export function useDiscoverMcpToolsMutation(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: () =>
      api<ApiResponse<McpDiscoverResponse>>(`/mcp-servers/${toValue(id)}/discover`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.mcpServers.detail(toValue(id)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.tools.active })
    }
  })
}

export function useTestMcpServerMutation(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useMutation({
    mutationFn: () =>
      api<ApiResponse<McpTestResponse>>(`/mcp-servers/${toValue(id)}/test`, { method: 'POST' })
  })
}

export function useToggleMcpToolMutation(serverId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (params: { toolId: string, isEnabled: boolean }) =>
      api<ApiResponse<McpServerToolOut>>(`/mcp-servers/${toValue(serverId)}/tools/${params.toolId}`, {
        method: 'PATCH',
        body: { is_enabled: params.isEnabled }
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.mcpServers.detail(toValue(serverId)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.tools.active })
    }
  })
}
