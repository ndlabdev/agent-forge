import { keepPreviousData } from '@tanstack/vue-query'
import type { CustomToolOut, CustomToolCreate, CustomToolUpdate, CustomToolTestResponse } from '~/types/custom-tool'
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
    mutationFn: (id: string) =>
      api(`/custom-tools/${id}`, { method: 'DELETE' }),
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
