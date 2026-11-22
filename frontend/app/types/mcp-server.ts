export interface McpServerOut {
  id: string
  user_id: string
  org_id: string | null
  name: string
  url: string
  /** Connected from the Apps page: the app's key (tools/mcp/directory.yaml). */
  app_key?: string | null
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
  /** Tools on (approved and enabled): what its agents can use. */
  tool_count: number
  /** Of the tools it offers: all; on and asking first; new (never turned on); changed while on (held back). */
  tools_total?: number
  tools_asking?: number
  tools_new?: number
  tools_changed?: number
  status?: McpServerStatus
  /** Live agents of its scope that have one of its tools. */
  used_by?: number
  /** Its OAuth sign-in stopped working (or was never done): someone must sign in. */
  needs_sign_in?: boolean
  last_checked_at?: string | null
  last_ok_at?: string | null
  oauth_signed_in_at?: string | null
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
  /** The secret each header (or "auth": the sign-in) takes its value from — names only. */
  secret_refs?: Record<string, string>
  oauth_signed_in_by_name?: string | null
  tools?: McpServerToolOut[]
}

export type McpServerStatus = 'needs_sign_in' | 'error' | 'not_checked' | 'tools_changed' | 'connected'

export interface McpServerCreate {
  name: string
  url: string
  transport?: string
  auth_type: string | null
  auth_config: Record<string, string> | null
  headers: Record<string, string>
  org_server: boolean
  /** Turned on as it is added — each only if its definition still has the hash the probe showed. */
  tools_on?: { name: string, hash: string }[]
}

export interface McpCreateResult extends McpServerOut {
  discover?: McpDiscoverResponse
  /** Asked for but left off: changed since the check, or not found. */
  tools_kept_off?: string[]
}

/** What the add form has so far, checked before anything is saved. */
export interface McpProbeRequest {
  url: string
  auth_type: string | null
  auth_config: Record<string, string> | null
  headers: Record<string, string>
  /** The organization's: {{SECRET}} values are its secrets. */
  org_server?: boolean
}

export interface McpProbeTool {
  name: string
  title: string | null
  description: string
  annotations: Record<string, unknown> | null
  risk: McpRisk
  flags: McpFlag[]
  /** Its definition's hash, sent back to turn it on as the server is added. */
  hash: string
  /** Left out when the answer would be too big: seen once the server is added. */
  input_schema?: Record<string, unknown>
}

export interface McpProbeResponse {
  connected: boolean
  reason?: McpFailure
  error?: string
  transport?: string
  protocol_version?: string | null
  /** What the server calls itself (its word): a suggested name. */
  server_name?: string | null
  /** It refused us: how it wants to be signed in to — its own sign-in page, or a token / key. */
  sign_in?: 'oauth' | 'token'

  elapsed_ms?: number
  tools_count?: number
  tools?: McpProbeTool[]
}

export type McpRisk = 'read_only' | 'writes' | 'destructive'
export type McpFailure = 'unreachable' | 'blocked' | 'auth' | 'not_mcp' | 'protocol' | 'timeout' | 'too_large' | 'secret' | 'sign_in'
export interface McpFlag { code: string, detail: string }

/** Why an agent's MCP tool doesn't reach its runs (ok: it does). */
export interface McpToolStatus {
  name: string
  tool: string | null
  server_id: string | null
  server_name: string | null
  reason: 'ok' | 'off' | 'changed' | 'gone' | 'server_deleted' | 'unknown'
}

export interface McpToolDefinition {
  name: string
  title: string | null
  description: string
  input_schema: Record<string, unknown>
  output_schema: Record<string, unknown> | null
  annotations: Record<string, unknown> | null
}

export interface McpServerUpdate {
  name?: string
  url?: string
  transport?: string
  auth_type?: string | null
  auth_config?: Record<string, string> | null
  /** Left out (with headers_keep): they stay as they are. Given: they are replaced. */
  headers?: Record<string, string>
  /** The saved headers to keep (their values never come back); the rest are dropped. */
  headers_keep?: string[]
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
  output_schema?: Record<string, unknown> | null
  /** The server's word on what it does (untrusted). */
  annotations?: Record<string, unknown> | null
  risk?: McpRisk
  /** new: never approved · approved · changed: differs from what was approved (held back) · gone: the server dropped it. */
  state?: 'new' | 'approved' | 'changed' | 'gone'
  flags?: McpFlag[]
  ask_before?: boolean
  is_enabled: boolean
  /** Its definition now, hashed: turning it on approves this one. */
  current_hash?: string | null
  /** A changed tool: what was approved, to review against (null: not kept). */
  approved_definition?: McpToolDefinition | null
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
  reason?: McpFailure
  elapsed_ms?: number
  tools_count?: number
  tool_names?: string[]
  error?: string
}

export interface McpOAuthFinish {
  state: string
  code: string
  iss: string | null
}

export interface McpUsage {
  days: number
  /** The agents using its tools that you may use. */
  agents: { id: string, name: string, tools: string[], asks_before: string[] }[]
  /** Agents using it that you can't see. */
  others: number
  tools: { id: string, name: string, used_by: number, calls: number, errors: number, median_ms: number | null }[]
}

export interface McpDirectoryEntry {
  key: string
  name: string
  url: string
  auth: 'none' | 'oauth' | 'bearer'
  description: string
  /** Its maker's documentation for the URL. */
  docs: string
  /** connected: we connected and listed its tools · sign_in_found: its sign-in was found (signing in needs an account). */
  checked: 'connected' | 'sign_in_found'
  checked_on: string
  suggested_tools: string[]
  /** The Apps page (docs/CONNECTIONS_PLAN.md). */
  category: AppCategory
  /** An Iconify name. */
  icon: string
  /** auto: Heedpilot registers itself when someone signs in · preregistered: only with Heedpilot's own OAuth app for it. */
  client: 'auto' | 'preregistered'
  note?: string | null
  /** Someone can connect it now (a preregistered one needs Heedpilot's OAuth app set up). */
  available?: boolean
}

export type AppCategory = 'crm' | 'helpdesk' | 'chat' | 'projects' | 'docs' | 'dev' | 'payments'

/** A connection to an app: an MCP server added from its directory entry. */
export interface AppConnection extends McpServerOut {
  signed_in_by_name?: string | null
}

export interface AppEntry extends McpDirectoryEntry {
  available: boolean
  /** This space's connections to it: yours, and the organization's (the one selected). */
  connections: AppConnection[]
}

export interface AppsResponse {
  apps: AppEntry[]
  /** Who may connect: you (a paid plan), the organization (its owner or an admin, a paid plan). */
  can_connect: { personal: boolean, org: boolean, org_name: string | null }
}

export interface McpToolChoice {
  id: string
  hash: string
  on: boolean
  ask_before: boolean
}
