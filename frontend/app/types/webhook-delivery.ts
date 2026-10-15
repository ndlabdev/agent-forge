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
  /** pending → sending → done, or retrying (next_attempt_at) → … → failed. */
  state?: 'pending' | 'sending' | 'retrying' | 'done' | 'failed'
  attempts?: number
  next_attempt_at?: string | null
  /** Where the run came from: api, chat, schedule, batch, webhook, widget, mcp, a2a. */
  source?: string | null
}
