import type { ApiResponse } from '~/types/api'
import type { Artifact } from '~/types/artifact'

/** Artifacts of a run or of a whole chat (latest version of each). */
export function useArtifactsQuery(params: MaybeRefOrGetter<{ runId?: string | null, sessionId?: string | null }>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => ['artifacts', toValue(params)]),
    queryFn: () => {
      const { runId, sessionId } = toValue(params)
      return api<ApiResponse<Artifact[]>>('/artifacts', { query: runId ? { run_id: runId } : { session_id: sessionId } })
    },
    enabled: computed(() => !!(toValue(params).runId || toValue(params).sessionId)),
    staleTime: 30_000
  })
}

export function useArtifactVersionQuery(id: MaybeRefOrGetter<string | null>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => ['artifact', toValue(id)]),
    queryFn: () => api<ApiResponse<Artifact>>(`/artifacts/${toValue(id)}`),
    enabled: computed(() => !!toValue(id))
  })
}
