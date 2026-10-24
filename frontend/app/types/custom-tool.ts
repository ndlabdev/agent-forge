export interface CustomToolOut {
  id: string
  user_id: string
  org_id: string | null
  name: string
  display_name: string
  description: string
  input_schema: Record<string, unknown>
  http_method: string
  url_template: string
  headers_template: Record<string, string>
  body_template: Record<string, unknown> | unknown[] | null
  query_params_template: Record<string, string> | null
  auth_type: string | null
  has_auth: boolean
  /** Added to an agent, it asks before running (by default: not a GET). */
  ask_before: boolean
  /** What its method says it does. */
  risk: 'read_only' | 'writes' | 'destructive'
  /** Live agents of its space that have it. */
  used_by: number
  timeout_seconds: number
  is_active: boolean
  test_payload: Record<string, unknown> | null
  created_at: string
  updated_at: string
  /** 'personal': your agents use it · 'org': only the organization's agents use it. */
  scope: 'personal' | 'org'
  /** You may change or delete it: yours, or the organization's as its owner or an admin. */
  can_manage: boolean
}

export interface CustomToolCreate {
  name: string
  display_name: string
  description: string
  input_schema: Record<string, unknown>
  http_method: string
  url_template: string
  headers_template: Record<string, string>
  body_template: Record<string, unknown> | unknown[] | null
  query_params_template: Record<string, string> | null
  auth_type: string | null
  auth_config: Record<string, string> | null
  timeout_seconds: number
  test_payload: Record<string, unknown> | null
  org_tool: boolean
  ask_before?: boolean | null
}

export interface CustomToolUpdate {
  display_name?: string
  description?: string
  input_schema?: Record<string, unknown>
  http_method?: string
  url_template?: string
  headers_template?: Record<string, string>
  body_template?: Record<string, unknown> | unknown[] | null
  query_params_template?: Record<string, string> | null
  auth_type?: string | null
  auth_config?: Record<string, string> | null
  timeout_seconds?: number
  test_payload?: Record<string, unknown> | null
  ask_before?: boolean
}

export interface CustomToolTestResponse {
  /** 0: nothing was sent (error_message says why). */
  status_code: number
  reason?: string
  headers: Record<string, string>
  body: string
  truncated?: boolean
  latency_ms: number
  is_error: boolean
  error_message: string | null
  /** What was sent, credentials masked. */
  request?: { method: string, url: string, headers: string[] } | null
}

export interface CustomToolUsage {
  days: number
  agents: { id: string, name: string, asks_before: boolean }[]
  others: number
  calls: number
  errors: number
  median_ms: number | null
}

export interface CustomToolTry {
  tool: Partial<CustomToolCreate>
  input_params: Record<string, unknown>
  /** Editing a saved tool: its saved credentials are used unless new ones are given. */
  tool_id?: string | null
}

export interface InputParameter {
  name: string
  type: string
  description: string
  required: boolean
}

export interface InputSchemaDefinition {
  properties?: Record<string, { type?: string, description?: string }>
  required?: string[]
}
