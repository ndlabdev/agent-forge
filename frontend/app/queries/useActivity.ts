import type { ApiResponse } from '~/types/api'
import type { ActivityFilter, ActivityPage } from '~/types/activity'
import { queryKeys } from '~/queries/keys'

/** The viewer's time zone: the days of the page are theirs. */
export function viewerTimeZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
  } catch {
    return 'UTC'
  }
}

function activityParams(f: ActivityFilter, cursor?: string, limit = 100): URLSearchParams {
  const params = new URLSearchParams({ period: String(f.period), tz: viewerTimeZone(), limit: String(limit) })
  if (f.kind) params.set('kind', f.kind)
  if (f.agent) params.set('agent_id', f.agent)
  if (f.person) params.set('actor_id', f.person)
  if (cursor) params.set('cursor', cursor)
  return params
}

/** The Activity page: the newest changes first, a page at a time; the first
 * page also has each day's runs. */
export function useActivityQuery(filter: MaybeRefOrGetter<ActivityFilter>) {
  const { api } = useApi()
  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.activity.filtered(toValue(filter))),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) =>
      api<ApiResponse<ActivityPage>>(`/activity?${activityParams(toValue(filter), pageParam)}`),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: last => last.data.next_cursor ?? undefined,
    staleTime: 30_000,
    refetchInterval: 60_000
  })
}

/** The Dashboard's latest changes (a few lines, grouped as on the page). */
export function useRecentActivityQuery(limit = 40) {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.activity.recent(limit),
    queryFn: () => api<ApiResponse<ActivityPage>>(`/activity?${activityParams({ period: 30 }, undefined, limit)}`),
    staleTime: 30_000,
    refetchInterval: 60_000
  })
}
