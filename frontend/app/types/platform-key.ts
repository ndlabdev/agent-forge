export type PlatformKeyScope
  = 'agents:read'
    | 'agents:write'
    | 'runs:read'
    | 'runs:create'
    | 'kb:read'
    | 'kb:write'
    | 'schedules:read'
    | 'schedules:write'
    | 'chat:create'
    | 'chat:read'
    | 'chat:update'
    | 'chat:delete'
    | 'evals:read'
    | 'evals:run'
    | 'approvals:read'
    | 'approvals:write'
    | 'usage:read'

export interface PlatformKey {
  id: string
  name: string
  key_prefix: string
  scopes: PlatformKeyScope[]
  /** The agents this key may reach, over the API and MCP / A2A (null = every agent of its space). */
  agent_ids?: string[] | null
  /** Its space: an organization's agents; null = its owner's personal agents. */
  org_id?: string | null
  org_name?: string | null
  is_active: boolean
  request_count: number
  error_count: number
  last_used_at: string | null
  expires_at: string | null
  created_at: string
}

export interface PlatformKeyCreated extends PlatformKey {
  plain_key: string
}

export interface PlatformKeyCreate {
  name: string
  scopes: PlatformKeyScope[]
  expires_in_days?: number | null
  agent_ids?: string[] | null
  org_id?: string | null
}

export interface PlatformKeyStats {
  key_id: string
  name: string
  request_count: number
  error_count: number
  last_used_at: string | null
  created_at: string
}
