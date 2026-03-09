import type { TransactionsResponse, CheckoutResponse, SubscriptionResponse, PortalResponse } from '~/types/billing'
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

export function useSubscribeMutation() {
  const { api } = useApi()

  return useMutation({
    mutationFn: (plan: 'pro' | 'business') =>
      api<CheckoutResponse>('/billing/subscribe', {
        method: 'POST',
        body: { plan }
      })
  })
}

export function usePortalMutation() {
  const { api } = useApi()

  return useMutation({
    mutationFn: () =>
      api<PortalResponse>('/billing/portal', {
        method: 'POST'
      })
  })
}

export function useSubscriptionQuery() {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.billing.subscription,
    queryFn: () => api<SubscriptionResponse>('/billing/subscription'),
    staleTime: 60_000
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
