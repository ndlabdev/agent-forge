import type { ApiResponse } from '~/types/api'
import type { BillingSummary, CheckoutOutcome, CheckoutResponse, CreditActivityResponse, PortalFlow, PortalResponse } from '~/types/billing'
import { queryKeys } from '~/queries/keys'
import { viewerTimeZone } from '~/queries/useActivity'

// Settings › Plan & credits (docs/BILLING_PLAN.md). The space is the one the
// server says (Showing): yours, or the organization's — so are the actions.

export function useBillingSummaryQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.billing.summary,
    queryFn: () => api<ApiResponse<BillingSummary>>('/billing/summary'),
    staleTime: 30_000
  })
}

export function useCreditActivityQuery(days = 14) {
  const { api } = useApi()
  return useInfiniteQuery({
    queryKey: queryKeys.billing.activity,
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const params = new URLSearchParams({ tz: viewerTimeZone(), days: String(days) })
      if (pageParam) params.set('before', pageParam)
      return api<CreditActivityResponse>(`/billing/activity?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: last => last.data?.next_before ?? undefined,
    staleTime: 30_000
  })
}

/** After Stripe sends you back: asked again every 2 s while the credits are
 * on their way (paid, the webhook not yet in), for 2 minutes at most. A bank
 * payment still clearing can take days: then it stops asking. */
export function useCheckoutOutcomeQuery(sessionId: Ref<string | null>) {
  const { api } = useApi()
  const since = Date.now()
  return useQuery({
    queryKey: computed(() => queryKeys.billing.checkout(sessionId.value ?? '')),
    queryFn: () => api<ApiResponse<CheckoutOutcome>>(`/billing/checkout/${encodeURIComponent(sessionId.value!)}`),
    enabled: computed(() => !!sessionId.value),
    refetchInterval: (q) => {
      const state = q.state.data?.data?.state
      if (state && state !== 'pending') return false
      return Date.now() - since < 120_000 ? 2000 : false
    },
    retry: false
  })
}

function prefix(org: boolean) {
  return org ? '/billing/org' : '/billing'
}

/** Buy a pack: Stripe's checkout, for you or the organization. */
export function useBuyCreditsMutation() {
  const { api } = useApi()
  return useMutation({
    mutationFn: ({ pack, org }: { pack: string, org: boolean }) =>
      api<CheckoutResponse>(`${prefix(org)}/checkout`, { method: 'POST', body: { pack } })
  })
}

/** Start a plan (no subscription yet): Stripe's checkout. */
export function useSubscribeMutation() {
  const { api } = useApi()
  return useMutation({
    mutationFn: ({ plan, org }: { plan: 'pro' | 'business', org: boolean }) =>
      api<CheckoutResponse>(`${prefix(org)}/subscribe`, { method: 'POST', body: { plan } })
  })
}

/** Manage billing (Stripe's portal), at a step when given one. */
export function usePortalMutation() {
  const { api } = useApi()
  return useMutation({
    mutationFn: ({ flow, org }: { flow?: PortalFlow, org: boolean }) =>
      api<PortalResponse>(`${prefix(org)}/portal`, { method: 'POST', body: flow ? { flow } : undefined })
  })
}
