import { queryKeys } from '~/queries/keys'

interface Transaction {
  id: string
  type: string
  amount: number
  balance_after: number
  description: string | null
  created_at: string | null
}

interface TransactionsResponse {
  status: string
  data: Transaction[]
  meta: { total: number, page: number, limit: number }
}

interface CheckoutResponse {
  status: string
  data: { url: string }
}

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
