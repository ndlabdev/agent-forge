export type PlatformKeyScope
  = 'agents:read'
    | 'agents:write'
    | 'runs:read'
    | 'runs:create'
    | 'workflows:read'
    | 'workflows:write'
    | 'workflows:run'
    | 'kb:read'
    | 'kb:write'
    | 'schedules:read'
    | 'schedules:write'
    | 'chat:create'
    | 'chat:read'
    | 'chat:update'
    | 'chat:delete'

export type PlatformKeyWebhookEvent
  = 'run.completed'
    | 'run.failed'
    | 'workflow_run.completed'
    | 'workflow_run.failed'

export interface PlatformKey {
  id: string
  name: string
  key_prefix: string
  scopes: PlatformKeyScope[]
  /** MCP / A2A: the agents this key may call (null = every agent opened to them). */
  agent_ids?: string[] | null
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
}

export interface PlatformKeyStats {
  key_id: string
  name: string
  request_count: number
  error_count: number
  last_used_at: string | null
  created_at: string
}

export interface PlatformKeyWebhook {
  id: string
  api_key_id: string
  url: string
  events: PlatformKeyWebhookEvent[]
  is_active: boolean
  created_at: string
}

export interface PlatformKeyWebhookCreated extends PlatformKeyWebhook {
  secret: string
}

export interface PlatformKeyWebhookCreate {
  url: string
  events: PlatformKeyWebhookEvent[]
}
