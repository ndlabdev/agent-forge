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
