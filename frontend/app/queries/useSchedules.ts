import type { ScheduleOut, ScheduleCreate, ScheduleUpdate, ScheduleListResponse, SchedulePreview } from '~/types/schedule'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

// All of an agent's schedules (at most 5 each, more for an organization's
// owner), refreshed now and then: how the last run went changes on its own.
export function useSchedulesQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.schedules.byAgent(toValue(agentId))),
    queryFn: () =>
      api<ScheduleListResponse>(`/agents/${toValue(agentId)}/schedules?page=1&limit=50`),
    staleTime: 15_000,
    refetchInterval: 30_000,
    placeholderData: (prev: ScheduleListResponse | undefined) => prev
  })
}

/** The next three times a schedule would run, and its task as a run gets it. */
export function useSchedulePreviewMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useMutation({
    mutationFn: (body: ScheduleCreate) =>
      api<ApiResponse<SchedulePreview>>(`/agents/${toValue(agentId)}/schedules/preview`, { method: 'POST', body })
  })
}

/** Run a schedule's task now (counted as the schedule's). */
export function useRunScheduleNowMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (scheduleId: string) =>
      api<ApiResponse<{ id: string }>>(`/agents/${toValue(agentId)}/schedules/${scheduleId}/run`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.schedules.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.runs.all })
    }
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
