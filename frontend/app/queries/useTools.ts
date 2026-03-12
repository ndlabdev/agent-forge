import type { ToolOut } from '~/types/tool'
import { queryKeys } from '~/queries/keys'

interface ToolListResponse {
  status: string
  data: ToolOut[]
}

export function useActiveToolsQuery() {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.tools.active,
    queryFn: () => api<ToolListResponse>('/tools'),
    staleTime: 5 * 60_000
  })
}
