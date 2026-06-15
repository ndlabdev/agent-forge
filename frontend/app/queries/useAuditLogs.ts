import type { AuditLog } from '~/types/audit-log'
import { queryKeys } from '~/queries/keys'

interface AuditLogListResponse {
  status: string
  data: AuditLog[]
  meta: { next_cursor: string | null, total: number }
}

export function useAuditLogsQuery(action: MaybeRefOrGetter<string | undefined> = undefined) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.auditLogs.list(toValue(action))),
    queryFn: ({ pageParam }) =>
      api<AuditLogListResponse>('/audit-logs', {
        params: {
          ...(pageParam ? { cursor: pageParam } : {}),
          ...(toValue(action) ? { action: toValue(action) } : {}),
          limit: 20
        }
      }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined
  })
}
