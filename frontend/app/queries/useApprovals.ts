import type { ApprovalDetail, ApprovalRequest } from '~/types/approval'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

/**
 * Returns a refetchInterval value that becomes `false` (paused) when the
 * page is hidden. See PRODUCTION_AUDIT FE-4 — without this, the 5s poll
 * keeps running in background tabs and drains battery + API quota.
 */
function pollWhenVisible(intervalMs: number) {
  return () => (import.meta.client && document.visibilityState === 'hidden' ? false : intervalMs)
}

export function useApprovalsQuery(statusFilter: string = 'pending') {
  const { api } = useApi()
  return useQuery({
    queryKey: [...queryKeys.approvals.list, statusFilter] as const,
    queryFn: () => api<ApiResponse<ApprovalRequest[]>>(`/approvals?status_filter=${statusFilter}`),
    refetchInterval: pollWhenVisible(5000),
    refetchIntervalInBackground: false,
    staleTime: 4000
  })
}

/** Pending approvals of one run — lets a paused run's page show its decision
 * card even after a reload (the live stream only carries new events). */
export function useRunPendingApprovalsQuery(
  runId: MaybeRefOrGetter<string>,
  enabled: MaybeRefOrGetter<boolean> = true
) {
  const { api } = useApi()
  return useQuery({
    enabled: computed(() => toValue(enabled) && !!toValue(runId)),
    queryKey: computed(() => [...queryKeys.approvals.list, 'run', toValue(runId)] as const),
    queryFn: () => api<ApiResponse<ApprovalRequest[]>>(
      `/approvals?status_filter=pending&run_id=${encodeURIComponent(toValue(runId))}`
    ),
    refetchInterval: pollWhenVisible(5000),
    refetchIntervalInBackground: false,
    staleTime: 4000
  })
}

/** One approval with agent/run context — the page a push notification opens.
 * Keyed under approvals.list so a decision invalidates it too. */
export function useApprovalQuery(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => [...queryKeys.approvals.list, 'detail', toValue(id)] as const),
    queryFn: () => api<ApiResponse<ApprovalDetail>>(`/approvals/${encodeURIComponent(toValue(id))}`),
    staleTime: 0
  })
}

export function usePendingApprovalCountQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.approvals.count,
    queryFn: () => api<ApiResponse<{ count: number }>>('/approvals/count'),
    refetchInterval: pollWhenVisible(10000),
    refetchIntervalInBackground: false,
    staleTime: 9000
  })
}

export function useDecideApprovalMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    // comment: when rejecting an approval step, what should change — the step that is redone is given it.
    mutationFn: ({ id, action, comment }: { id: string, action: 'approve' | 'reject', comment?: string }) =>
      api<ApiResponse<ApprovalRequest>>(`/approvals/${id}/decide`, {
        method: 'POST',
        body: { action, ...(action === 'reject' && comment?.trim() ? { comment: comment.trim() } : {}) }
      }),
    // Also on an error: it may have been decided elsewhere or have expired (APPROVAL_EXPIRED).
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.approvals.list })
      queryClient.invalidateQueries({ queryKey: queryKeys.approvals.count })
    }
  })
}
