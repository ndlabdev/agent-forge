export interface WebhookOut {
  id: string
  agent_id: string
  trigger_token: string
  trigger_url: string
  callback_url: string | null
  callback_secret_hint: string | null
  events: string[]
  is_active: boolean
  last_triggered_at: string | null
  last_callback_at: string | null
  total_triggers: number
  created_at: string
  updated_at: string
  /** Which runs send a callback, by where they came from. */
  sources?: string[]
  consecutive_failures?: number
  /** Set when deliveries kept failing: the callback is paused until saved again. */
  callback_paused_reason?: string | null
}

export interface WebhookResponse {
  status: string
  /** null: the agent has no webhook yet — enabling it makes its trigger URL. */
  data: WebhookOut | null
}

export interface WebhookUpdate {
  callback_url?: string | null
  callback_secret?: string
  events?: string[]
  is_active?: boolean
  sources?: string[]
}

export interface WebhookTestResult {
  status_code: number | null
  delivered: boolean
  error?: string
  duration_ms: number
  request_payload: Record<string, unknown>
  response_body: string | null
  has_signature: boolean
}
