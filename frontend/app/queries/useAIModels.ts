import type { AIModelOut } from '~/types/ai-model'
import { queryKeys } from '~/queries/keys'

interface AIModelListResponse {
  status: string
  data: AIModelOut[]
}

export function useAIModelsQuery() {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.aiModels.active,
    queryFn: () => api<AIModelListResponse>('/ai-models'),
    staleTime: 5 * 60_000,
  })
}
