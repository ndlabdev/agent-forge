import type { AuditGroup, AuditListResponse } from '~/types/settings'
import { queryKeys } from '~/queries/keys'
import { viewerTimeZone } from '~/queries/useActivity'

/** Your security log, repeats put together by day (in your time zone), of
 * some groups or all (docs/SETTINGS_PLAN.md S2). */
export function useAuditLogsQuery(groups: MaybeRefOrGetter<AuditGroup[]> = [], limit = 20) {
  const { api } = useApi()
  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.auditLogs.list({ groups: toValue(groups), limit })),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const params = new URLSearchParams({ limit: String(limit), tz: viewerTimeZone() })
      for (const g of toValue(groups)) params.append('group', g)
      if (pageParam) params.set('cursor', pageParam)
      return api<AuditListResponse>(`/audit-logs?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    staleTime: 30_000
  })
}
