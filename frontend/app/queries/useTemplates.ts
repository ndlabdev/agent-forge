import type { AgentOut } from '~/types/agent'
import type { AgentTemplateListResponse } from '~/types/agent-template'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useTemplatesQuery() {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.templates.all,
    queryFn: () => api<AgentTemplateListResponse>('/templates'),
    staleTime: 10 * 60_000,
  })
}

export function useCloneTemplateMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (templateId: string) =>
      api<ApiResponse<AgentOut>>(`/templates/${templateId}/clone`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.all })
    }
  })
}
