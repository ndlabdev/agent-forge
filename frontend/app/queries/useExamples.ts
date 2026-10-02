import type { ApiResponse } from '~/types/api'
import type { AgentExample, ExampleSuggestion } from '~/types/example'
import { queryKeys } from '~/queries/keys'

export function useExamplesQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.examples.byAgent(toValue(agentId))),
    queryFn: () => api<ApiResponse<AgentExample[]>>(`/agents/${toValue(agentId)}/examples`)
  })
}

export function useExampleSuggestionsQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.examples.suggestions(toValue(agentId))),
    queryFn: () => api<ApiResponse<ExampleSuggestion[]>>(`/agents/${toValue(agentId)}/examples/suggestions`)
  })
}

export function useCreateExampleMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ agentId, runId }: { agentId: string, runId: string }) =>
      api<ApiResponse<AgentExample>>(`/agents/${agentId}/examples`, { method: 'POST', body: { run_id: runId } }),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.examples.byAgent(variables.agentId) })
    }
  })
}

export function useUpdateExampleMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ agentId, exampleId, isActive }: { agentId: string, exampleId: string, isActive: boolean }) =>
      api<ApiResponse<AgentExample>>(`/agents/${agentId}/examples/${exampleId}`, {
        method: 'PATCH',
        body: { is_active: isActive }
      }),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.examples.byAgent(variables.agentId) })
    }
  })
}

export function useDeleteExampleMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ agentId, exampleId }: { agentId: string, exampleId: string }) =>
      api(`/agents/${agentId}/examples/${exampleId}`, { method: 'DELETE' }),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.examples.byAgent(variables.agentId) })
    }
  })
}
