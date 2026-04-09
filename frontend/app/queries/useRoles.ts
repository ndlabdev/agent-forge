import type { OrgRole } from '~/types/role'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useChangeRoleMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ userId, role }: { userId: string, role: OrgRole }) =>
      api<ApiResponse<{ user_id: string, role: string }>>(`/orgs/members/${userId}/role`, {
        method: 'PATCH',
        body: { role }
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.org.members })
    }
  })
}
