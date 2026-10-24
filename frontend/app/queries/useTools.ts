import type { ToolOut } from '~/types/tool'
import { queryKeys } from '~/queries/keys'

interface ToolListResponse {
  status: string
  data: ToolOut[]
}

/** Built-in tools and yours — and the custom / MCP tools of *orgId* (an
 *  agent's organization, when editing one) or else of the organization
 *  selected in the app. */
export function useActiveToolsQuery(orgId?: MaybeRefOrGetter<string | null | undefined>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => [...queryKeys.tools.active, toValue(orgId) ?? null]),
    queryFn: () => {
      const org = toValue(orgId)
      return api<ToolListResponse>('/tools', org ? { query: { org_id: org } } : {})
    },
    staleTime: 5 * 60_000
  })
}

export interface ToolStatus {
  name: string
  source: 'mcp' | 'custom'
  tool: string | null
  server_id: string | null
  server_name: string | null
  /** ok · MCP: off | changed | gone | server_deleted · custom: deleted · unknown. */
  reason: 'ok' | 'off' | 'changed' | 'gone' | 'server_deleted' | 'deleted' | 'unknown'
}

/** Why an agent's tools (those the picker doesn't list) don't reach its runs. */
export function useToolStatusQuery(names: MaybeRefOrGetter<string[]>, orgId?: MaybeRefOrGetter<string | null | undefined>) {
  const { api } = useApi()
  const wanted = computed(() => [...new Set(toValue(names))].sort().slice(0, 50))

  return useQuery({
    queryKey: computed(() => [...queryKeys.tools.active, 'status', wanted.value, toValue(orgId) ?? null]),
    queryFn: () => {
      const params = new URLSearchParams()
      for (const n of wanted.value) params.append('names', n)
      const org = toValue(orgId)
      if (org) params.set('org_id', org)
      return api<{ status: string, data: ToolStatus[] }>(`/tools/status?${params}`)
    },
    enabled: computed(() => wanted.value.length > 0),
    staleTime: 30_000
  })
}
