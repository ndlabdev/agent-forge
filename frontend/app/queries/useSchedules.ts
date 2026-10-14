import type { ScheduleOut, ScheduleCreate, ScheduleUpdate, ScheduleListResponse } from '~/types/schedule'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useSchedulesQuery(agentId: MaybeRefOrGetter<string>, page: MaybeRefOrGetter<number> = 1) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.schedules.byAgent(toValue(agentId), toValue(page))),
    queryFn: () =>
      api<ScheduleListResponse>(`/agents/${toValue(agentId)}/schedules?page=${toValue(page)}&limit=5`),
    staleTime: 5 * 60_000,
    placeholderData: (prev: ScheduleListResponse | undefined) => prev
  })
}

export function useCreateScheduleMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: ScheduleCreate) =>
      api<ApiResponse<ScheduleOut>>(`/agents/${toValue(agentId)}/schedules`, {
        method: 'POST',
        body: data
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.schedules.all })
    }
  })
}

export function useUpdateScheduleMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ scheduleId, data }: { scheduleId: string, data: ScheduleUpdate }) =>
      api<ApiResponse<ScheduleOut>>(`/agents/${toValue(agentId)}/schedules/${scheduleId}`, {
        method: 'PUT',
        body: data
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.schedules.all })
    }
  })
}

export function useDeleteScheduleMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (scheduleId: string) =>
      api(`/agents/${toValue(agentId)}/schedules/${scheduleId}`, {
        method: 'DELETE'
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.schedules.all })
    }
  })
}

export function useReorderSchedulesMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (scheduleIds: string[]) =>
      api<ScheduleListResponse>(`/agents/${toValue(agentId)}/schedules/reorder`, {
        method: 'PATCH',
        body: { schedule_ids: scheduleIds }
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.schedules.all })
    }
  })
}

export function useToggleScheduleMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    // Says which (pause / resume): a click sent twice can't flip it back.
    mutationFn: ({ scheduleId, isActive }: { scheduleId: string, isActive: boolean }) =>
      api<ApiResponse<ScheduleOut>>(`/agents/${toValue(agentId)}/schedules/${scheduleId}/toggle`, {
        method: 'PATCH',
        body: { is_active: isActive }
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.schedules.all })
    }
  })
}
