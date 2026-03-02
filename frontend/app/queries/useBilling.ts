import type { TransactionsResponse, CheckoutResponse } from '~/types/billing'
import { queryKeys } from '~/queries/keys'

export function useCheckoutMutation() {
  const { api } = useApi()

  return useMutation({
    mutationFn: (pack: string) =>
      api<CheckoutResponse>('/billing/checkout', {
        method: 'POST',
        body: { pack }
      })
  })
}

export function useTransactionsQuery(page: Ref<number>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.billing.transactions(page.value)),
    queryFn: () =>
      api<TransactionsResponse>(`/billing/transactions?page=${page.value}&limit=10`),
    placeholderData: (prev: TransactionsResponse | undefined) => prev,
    staleTime: 60_000
  })
}
