export interface McpServerOut {
  id: string
  user_id: string
  org_id: string | null
  name: string
  url: string
  /** Six characters, never changed: part of its tools' names. */
  handle?: string
  /** What it was found to speak: 'auto' (not yet known) | 'streamable_http' | 'sse'. */
  transport: string
  protocol_version?: string | null
  auth_type: string | null
  has_auth: boolean
  is_active: boolean
  last_discovered_at: string | null
  last_error?: string | null
  tool_count: number
  created_at: string
  updated_at: string
  /** 'personal': your agents use it · 'org': only the organization's agents use it. */
  scope: 'personal' | 'org'
  /** You may change it: yours, or the organization's as its owner or an admin. */
  can_manage: boolean
}

export interface McpServerDetailOut extends McpServerOut {
  /** Its own headers' names — their values are secret and never sent back. */
  header_names: string[]
  tools?: McpServerToolOut[]
}

export interface McpServerCreate {
  name: string
  url: string
  transport: string
  auth_type: string | null
  auth_config: Record<string, string> | null
  headers: Record<string, string>
  org_server: boolean
}

export interface McpServerUpdate {
  name?: string
  url?: string
  transport?: string
  auth_type?: string | null
  auth_config?: Record<string, string> | null
  /** Left out: they stay as they are. Given: they are replaced. */
  headers?: Record<string, string>
}

export interface McpServerToolOut {
  id: string
  server_id: string
  name: string
  /** The name agents and models know it by (mcp_<handle>_<name>). */
  call_name?: string
  title?: string | null
  description: string | null
  input_schema: Record<string, unknown>
  /** The server's word on what it does (untrusted). */
  annotations?: Record<string, unknown> | null
  risk?: 'read_only' | 'writes' | 'destructive'
  /** new: never approved · approved · changed: differs from what was approved (held back) · gone: the server dropped it. */
  state?: 'new' | 'approved' | 'changed' | 'gone'
  flags?: { code: string, detail: string }[]
  ask_before?: boolean
  is_enabled: boolean
  created_at: string
}

export interface McpDiscoverResponse {
  tools_changed?: string[]
  transport?: string | null
  protocol_version?: string | null
  tools_found: number
  tools_added: number
  tools_removed: number
  errors: string[]
}

export interface McpTestResponse {
  connected: boolean
  transport?: string
  protocol_version?: string | null
  /** Why it failed: unreachable | blocked | auth | not_mcp | protocol | timeout | too_large. */
  reason?: string
  tools_count?: number
  tool_names?: string[]
  error?: string
}
