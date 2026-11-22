import type { AppsResponse, McpServerOut, McpServerToolOut, McpToolChoice } from '~/types/mcp-server'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

/** The Apps page (docs/CONNECTIONS_PLAN.md): the app catalogue and this space's connections. */
export function useAppsQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.apps.all,
    queryFn: () => api<ApiResponse<AppsResponse>>('/apps')
  })
}

/** Connect an app: the space's connection, then its sign-in page (OAuth) or its tools listed. */
export function useConnectAppMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ key, org }: { key: string, org: boolean }) =>
      api<ApiResponse<{ server: McpServerOut, authorization_url: string | null }>>(`/apps/${encodeURIComponent(key)}/connect`, {
        method: 'POST', body: { org }
      }),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.apps.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.mcpServers.all })
    }
  })
}

/** Turn a connection's tools on or off as chosen on its list (each approved as shown, by its hash). */
export function useApplyMcpToolsMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ serverId, tools }: { serverId: string, tools: McpToolChoice[] }) =>
      api<ApiResponse<{ tools: McpServerToolOut[], kept: string[] }>>(`/mcp-servers/${serverId}/tools/apply`, {
        method: 'POST', body: { tools }
      }),
    onSuccess: (_res, { serverId }) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.apps.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.mcpServers.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.mcpServers.detail(serverId) })
      queryClient.invalidateQueries({ queryKey: queryKeys.tools.active })
    }
  })
}
