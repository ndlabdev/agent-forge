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
  meta: { total: number; page: number; limit: number }
}

export interface CheckoutResponse {
  status: string
  data: { url: string }
}
