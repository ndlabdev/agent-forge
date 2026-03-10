export interface Transaction {
  id: string
  type: string
  amount: number
  balance_after: number
  description: string | null
  created_at: string | null
}

export interface TransactionsResponse {
  status: string
  data: Transaction[]
  meta: { total: number, page: number, limit: number }
}

export interface CheckoutResponse {
  status: string
  data: { url: string }
}

export interface SubscriptionOut {
  plan: string | null
  status: string | null
  current_period_end: string | null
  cancel_at_period_end: boolean
}

export interface SubscriptionResponse {
  status: string
  data: SubscriptionOut
}

export interface PortalResponse {
  status: string
  data: { url: string }
}
