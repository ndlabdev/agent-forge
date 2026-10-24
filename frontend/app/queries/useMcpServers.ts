import { keepPreviousData } from '@tanstack/vue-query'
import type { McpServerOut, McpServerDetailOut, McpServerCreate, McpServerUpdate, McpServerToolOut, McpDiscoverResponse, McpTestResponse, McpCreateResult, McpProbeRequest, McpProbeResponse, McpToolStatus, McpOAuthFinish, McpUsage, McpDirectoryEntry } from '~/types/mcp-server'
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
      api<ApiResponse<McpCreateResult>>('/mcp-servers', { method: 'POST', body: data }),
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
    // detach: take its tools out of the agents that have them first (else 409 MCP_SERVER_IN_USE).
    mutationFn: (params: { id: string, detach?: boolean }) =>
      api(`/mcp-servers/${params.id}${params.detach ? '?detach=true' : ''}`, { method: 'DELETE' }),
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
    // isEnabled true approves the tool as it is now (a new or changed one);
    // askBefore false: it only reads — agents run it without asking.
    mutationFn: (params: { toolId: string, isEnabled?: boolean, askBefore?: boolean }) =>
      api<ApiResponse<McpServerToolOut>>(`/mcp-servers/${toValue(serverId)}/tools/${params.toolId}`, {
        method: 'PATCH',
        body: {
          ...(params.isEnabled !== undefined ? { is_enabled: params.isEnabled } : {}),
          ...(params.askBefore !== undefined ? { ask_before: params.askBefore } : {})
        }
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.mcpServers.detail(toValue(serverId)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.tools.active })
    }
  })
}

/** "Check server" on the add form: nothing is saved. */
export function useProbeMcpServerMutation() {
  const { api } = useApi()

  return useMutation({
    mutationFn: (data: McpProbeRequest) =>
      api<ApiResponse<McpProbeResponse>>('/mcp-servers/probe', { method: 'POST', body: data })
  })
}

/** Why an agent's MCP tools (those the picker doesn't list) don't reach its runs. */
export function useMcpToolStatusQuery(names: MaybeRefOrGetter<string[]>, orgId?: MaybeRefOrGetter<string | null | undefined>) {
  const { api } = useApi()
  const wanted = computed(() => [...new Set(toValue(names))].sort().slice(0, 50))

  return useQuery({
    queryKey: computed(() => queryKeys.mcpServers.toolStatus(wanted.value, toValue(orgId) ?? null)),
    queryFn: () => {
      const params = new URLSearchParams()
      for (const n of wanted.value) params.append('names', n)
      const org = toValue(orgId)
      if (org) params.set('org_id', org)
      return api<ApiResponse<McpToolStatus[]>>(`/mcp-servers/tool-status?${params}`)
    },
    enabled: computed(() => wanted.value.length > 0),
    staleTime: 30_000
  })
}

/** Sign in to an OAuth server: the address of its sign-in page. */
export function useStartMcpOAuthMutation() {
  const { api } = useApi()

  return useMutation({
    mutationFn: (serverId: string) =>
      api<ApiResponse<{ authorization_url: string }>>(`/mcp-servers/${serverId}/oauth/start`, { method: 'POST' })
  })
}

/** Back from the sign-in page. */
export function useFinishMcpOAuthMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (body: McpOAuthFinish) =>
      api<ApiResponse<McpServerDetailOut & { discover?: McpDiscoverResponse }>>('/mcp-servers/oauth/finish', { method: 'POST', body }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.mcpServers.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.tools.active })
    }
  })
}

export function useMcpSignOutMutation(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: () => api<ApiResponse<McpServerDetailOut>>(`/mcp-servers/${toValue(id)}/oauth`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.mcpServers.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.tools.active })
    }
  })
}

export function useMcpUsageQuery(id: MaybeRefOrGetter<string>, enabled?: MaybeRefOrGetter<boolean>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => [...queryKeys.mcpServers.detail(toValue(id)), 'usage'] as const),
    queryFn: () => api<ApiResponse<McpUsage>>(`/mcp-servers/${toValue(id)}/usage`),
    enabled: enabled != null ? computed(() => toValue(enabled)) : undefined,
    staleTime: 60_000
  })
}

/** Servers we connected to ourselves (backend tools/mcp/directory.yaml). */
export function useMcpDirectoryQuery() {
  const { api } = useApi()

  return useQuery({
    queryKey: [...queryKeys.mcpServers.all, 'directory'] as const,
    queryFn: () => api<ApiResponse<McpDirectoryEntry[]>>('/mcp-servers/directory'),
    staleTime: 3_600_000
  })
}
