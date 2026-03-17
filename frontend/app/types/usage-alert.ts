export interface UsageAlertOut {
  id: string | null
  user_id: string
  low_credit_enabled: boolean
  low_credit_threshold: number
  monthly_budget_enabled: boolean
  monthly_budget_limit: number
  alert_in_app: boolean
  alert_email: boolean
  last_low_credit_alert_at: string | null
  last_budget_alert_at: string | null
  monthly_spending: number
  created_at: string | null
  updated_at: string | null
}

export interface UsageAlertUpdate {
  low_credit_enabled: boolean
  low_credit_threshold: number
  monthly_budget_enabled: boolean
  monthly_budget_limit: number
  alert_in_app: boolean
  alert_email: boolean
}
