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
  body_template: Record<string, unknown> | null
  query_params_template: Record<string, string> | null
  auth_type: string | null
  has_auth: boolean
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
  body_template: Record<string, unknown> | null
  query_params_template: Record<string, string> | null
  auth_type: string | null
  auth_config: Record<string, string> | null
  timeout_seconds: number
  test_payload: Record<string, unknown> | null
  org_tool: boolean
}

export interface CustomToolUpdate {
  display_name?: string
  description?: string
  input_schema?: Record<string, unknown>
  http_method?: string
  url_template?: string
  headers_template?: Record<string, string>
  body_template?: Record<string, unknown> | null
  query_params_template?: Record<string, string> | null
  auth_type?: string | null
  auth_config?: Record<string, string> | null
  timeout_seconds?: number
  test_payload?: Record<string, unknown> | null
}

export interface CustomToolTestResponse {
  status_code: number
  headers: Record<string, string>
  body: string
  latency_ms: number
  is_error: boolean
  error_message: string | null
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
