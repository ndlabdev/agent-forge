export interface Secret {
  id: string
  name: string
  description: string | null
  is_active: boolean
  last_used_at: string | null
  created_at: string
  updated_at: string
}

export interface SecretCreate {
  name: string
  value: string
  description?: string
}

export interface SecretUpdate {
  value?: string
  description?: string
}
