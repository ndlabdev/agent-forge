export interface Secret {
  id: string
  name: string
  description: string | null
  /** Sites where the Browser Agent may type it; null — the browser can't use it. */
  browser_domains: string[] | null
  is_active: boolean
  last_used_at: string | null
  created_at: string
  updated_at: string
}

export interface SecretCreate {
  name: string
  value: string
  description?: string
  browser_domains?: string[]
}

export interface SecretUpdate {
  value?: string
  description?: string
  /** [] clears it */
  browser_domains?: string[]
}
