export interface PlatformKey {
  id: string
  name: string
  key_prefix: string
  scopes: string[]
  is_active: boolean
  last_used_at: string | null
  expires_at: string | null
  created_at: string
}

export interface PlatformKeyCreated extends PlatformKey {
  plain_key: string
}

export interface PlatformKeyCreate {
  name: string
  scopes: string[]
  expires_in_days?: number | null
}

export const VALID_SCOPES = [
  'agents:read',
  'agents:write',
  'runs:read',
  'runs:create',
] as const

export type PlatformKeyScope = typeof VALID_SCOPES[number]
