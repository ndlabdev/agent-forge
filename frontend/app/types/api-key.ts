export interface ApiKey {
  id: string
  provider: string
  key_hint: string | null
  is_active: boolean
  last_used_at: string | null
  created_at: string
}

export interface ApiKeyCreate {
  provider: string
  api_key: string
}
