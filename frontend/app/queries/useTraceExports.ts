import type { TraceExport, TraceExportCreate, TraceExportUpdate, TraceTestResult } from '~/types/traceExport'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useTraceExportsQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.traceExports.all,
    queryFn: () => api<ApiResponse<TraceExport[]>>('/trace-exports')
  })
}

function useInvalidate() {
  const queryClient = useQueryClient()
  return () => queryClient.invalidateQueries({ queryKey: queryKeys.traceExports.all })
}

export function useCreateTraceExportMutation() {
  const { api } = useApi()
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (data: TraceExportCreate) => api<ApiResponse<TraceExport>>('/trace-exports', { method: 'POST', body: data }),
    onSuccess: invalidate
  })
}

export function useUpdateTraceExportMutation() {
  const { api } = useApi()
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({ id, data }: { id: string, data: TraceExportUpdate }) =>
      api<ApiResponse<TraceExport>>(`/trace-exports/${id}`, { method: 'PUT', body: data }),
    onSuccess: invalidate
  })
}

export function useDeleteTraceExportMutation() {
  const { api } = useApi()
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (id: string) => api(`/trace-exports/${id}`, { method: 'DELETE' }),
    onSuccess: invalidate
  })
}

export function useTestTraceExportMutation() {
  const { api } = useApi()
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (id: string) => api<ApiResponse<TraceTestResult>>(`/trace-exports/${id}/test`, { method: 'POST' }),
    onSettled: invalidate
  })
}
