import type { ApprovalRequest } from '~/types/approval'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useApprovalsQuery(statusFilter: string = 'pending') {
  const { api } = useApi()
  return useQuery({
    queryKey: [...queryKeys.approvals.list, statusFilter] as const,
    queryFn: () => api<ApiResponse<ApprovalRequest[]>>(`/approvals?status_filter=${statusFilter}`),
    refetchInterval: 5000,
    staleTime: 4000
  })
}

export function usePendingApprovalCountQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.approvals.count,
    queryFn: () => api<ApiResponse<{ count: number }>>('/approvals/count'),
    refetchInterval: 10000,
    staleTime: 9000
  })
}

export function useDecideApprovalMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, action }: { id: string, action: 'approve' | 'reject' }) =>
      api<ApiResponse<ApprovalRequest>>(`/approvals/${id}/decide`, {
        method: 'POST',
        body: { action }
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.approvals.list })
      queryClient.invalidateQueries({ queryKey: queryKeys.approvals.count })
    }
  })
}
