import { keepPreviousData } from '@tanstack/vue-query'
import type { CustomToolOut, CustomToolCreate, CustomToolUpdate, CustomToolTestResponse, CustomToolTry, CustomToolUsage } from '~/types/custom-tool'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useCustomToolsQuery(filters: MaybeRef<{ search?: string, method?: string }> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.customTools.filtered(toValue(filters))),
    queryFn: () => {
      const f = toValue(filters)
      const params = new URLSearchParams()
      if (f.search) params.set('search', f.search)
      if (f.method) params.set('method', f.method)
      const qs = params.toString()
      return api<ApiResponse<CustomToolOut[]>>(`/custom-tools${qs ? `?${qs}` : ''}`)
    },
    placeholderData: keepPreviousData
  })
}

export function useCustomToolQuery(id: MaybeRefOrGetter<string>, enabled?: MaybeRefOrGetter<boolean>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.customTools.detail(toValue(id))),
    queryFn: () => api<ApiResponse<CustomToolOut>>(`/custom-tools/${toValue(id)}`),
    enabled: enabled != null ? computed(() => toValue(enabled)) : undefined
  })
}

export function useCreateCustomToolMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: CustomToolCreate) =>
      api<ApiResponse<CustomToolOut>>('/custom-tools', { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.customTools.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.tools.active })
    }
  })
}

export function useUpdateCustomToolMutation(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: CustomToolUpdate) =>
      api<ApiResponse<CustomToolOut>>(`/custom-tools/${toValue(id)}`, { method: 'PUT', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.customTools.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.customTools.detail(toValue(id)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.tools.active })
    }
  })
}

export function useDeleteCustomToolMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    // detach: take it out of the agents that have it first (else 409 CUSTOM_TOOL_IN_USE).
    mutationFn: (params: { id: string, detach?: boolean }) =>
      api(`/custom-tools/${params.id}${params.detach ? '?detach=true' : ''}`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.customTools.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.tools.active })
    }
  })
}

export function useTestCustomToolMutation(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useMutation({
    mutationFn: (inputParams: Record<string, unknown>) =>
      api<ApiResponse<CustomToolTestResponse>>(`/custom-tools/${toValue(id)}/test`, {
        method: 'POST',
        body: { input_params: inputParams }
      })
  })
}

/** "Try it" in the editor: the tool as written, nothing saved. */
export function useTryCustomToolMutation() {
  const { api } = useApi()

  return useMutation({
    mutationFn: (body: CustomToolTry) =>
      api<ApiResponse<CustomToolTestResponse>>('/custom-tools/try', { method: 'POST', body })
  })
}

export function useCustomToolUsageQuery(id: MaybeRefOrGetter<string>, enabled?: MaybeRefOrGetter<boolean>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => [...queryKeys.customTools.detail(toValue(id)), 'usage'] as const),
    queryFn: () => api<ApiResponse<CustomToolUsage>>(`/custom-tools/${toValue(id)}/usage`),
    enabled: enabled != null ? computed(() => toValue(enabled)) : undefined,
    staleTime: 60_000
  })
}
