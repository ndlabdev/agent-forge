import type { OrgActivity, OrgActivityFilters } from '~/types/org-activity'
import { queryKeys } from '~/queries/keys'

interface OrgActivityListResponse {
  status: string
  data: OrgActivity[]
  meta: { next_cursor: string | null; total: number | null }
}

export function useOrgActivitiesQuery(filters: MaybeRefOrGetter<OrgActivityFilters> = {}) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.orgActivities.filtered(toValue(filters))),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const f = toValue(filters)
      const params = new URLSearchParams({ limit: '20' })
      if (f.eventType) params.set('event_type', f.eventType)
      if (f.targetType) params.set('target_type', f.targetType)
      if (pageParam) params.set('cursor', pageParam)
      return api<OrgActivityListResponse>(`/org-activities?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    staleTime: 30_000,
    refetchInterval: 30_000,
  })
}

export function useRecentActivitiesQuery(limit = 5) {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.orgActivities.all,
    queryFn: () => api<OrgActivityListResponse>(`/org-activities?limit=${limit}`),
    staleTime: 30_000,
    refetchInterval: 30_000,
  })
}
