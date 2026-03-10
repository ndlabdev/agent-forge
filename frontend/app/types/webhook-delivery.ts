export interface WebhookDelivery {
  id: string
  webhook_id: string
  run_id: string | null
  event: string
  url: string
  status_code: number | null
  success: boolean
  error_message: string | null
  duration_ms: number | null
  created_at: string
}
