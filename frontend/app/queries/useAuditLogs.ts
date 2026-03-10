import type { AuditLog } from '~/types/audit-log'
import { queryKeys } from '~/queries/keys'

interface AuditLogListResponse {
  status: string
  data: AuditLog[]
  meta: { next_cursor: string | null; total: number }
}

export function useAuditLogsQuery() {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: queryKeys.auditLogs.all,
    queryFn: ({ pageParam }) =>
      api<AuditLogListResponse>('/audit-logs', {
        params: {
          ...(pageParam ? { cursor: pageParam } : {}),
          limit: 20
        }
      }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) => lastPage.meta?.next_cursor ?? undefined,
    staleTime: 60_000
  })
}
