import { useUserQuery } from '~/queries/useUser'

export function useCreditsQuery() {
  const { data, ...rest } = useUserQuery()

  return {
    ...rest,
    data: computed(() => data.value?.data?.credits ?? 0)
  }
}
