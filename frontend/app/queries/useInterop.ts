import type { ApiResponse } from '~/types/api'
import type { InteropSettings, InteropUpdate } from '~/types/interop'

export function useInteropQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => ['interop', toValue(agentId)]),
    queryFn: () => api<ApiResponse<InteropSettings>>(`/agents/${toValue(agentId)}/interop`)
  })
}

export function useUpdateInteropMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: InteropUpdate) =>
      api<ApiResponse<InteropSettings>>(`/agents/${toValue(agentId)}/interop`, { method: 'PUT', body }),
    onSuccess: res => qc.setQueryData(['interop', toValue(agentId)], res)
  })
}
