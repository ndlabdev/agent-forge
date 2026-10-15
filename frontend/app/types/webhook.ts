export interface WebhookOut {
  id: string
  agent_id: string
  /** Only right after the URL was made (enable the first time, regenerate): shown once. */
  trigger_url: string | null
  /** The last 4 characters of the URL's secret. */
  token_hint?: string | null
  /** What the JSON a trigger is sent becomes: {{payload}}, {{payload.a.b}}. */
  task_template?: string | null
  /** Whoever calls the trigger URL gets the run's answer back (?wait). Off by default. */
  return_result?: boolean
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
  task_template?: string | null
  return_result?: boolean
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

/** A member's webhook on an organization's agent, as its owner sees it. */
export interface MemberWebhook {
  id: string
  user_id: string
  owner_name: string
  is_active: boolean
  /** The callback's host only — a URL may carry a secret. */
  callback_host: string | null
  total_triggers: number
  last_triggered_at: string | null
  last_callback_at: string | null
}
