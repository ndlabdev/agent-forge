import type { UserOut } from '~/types/user'
import { queryKeys } from '~/queries/keys'

export function useCreditsQuery() {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.credits.balance,
    queryFn: async () => {
      const res = await api<{ status: string; data: UserOut }>('/api/v1/users/me')
      return res.data.credits
    }
  })
}
