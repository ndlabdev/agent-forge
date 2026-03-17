import * as v from 'valibot'

// Synced with backend: app/schemas/usage_alert.py
export const usageAlertSchema = v.object({
  low_credit_enabled: v.boolean(),
  low_credit_threshold: v.pipe(v.number(), v.minValue(1), v.maxValue(10000)),
  monthly_budget_enabled: v.boolean(),
  monthly_budget_limit: v.pipe(v.number(), v.minValue(0), v.maxValue(100000)),
  alert_in_app: v.boolean(),
  alert_email: v.boolean(),
})

export type UsageAlertForm = v.InferOutput<typeof usageAlertSchema>
