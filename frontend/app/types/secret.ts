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
  /** 'personal': yours, used by your agents · 'org': the organization's, used only by its agents. */
  scope: 'personal' | 'org'
  /** You may change or delete it: yours, or the organization's as its owner or an admin. */
  can_manage: boolean
  /** You added it (an organization's secret you added can be taken back as yours). */
  added_by_you: boolean
}

export interface SecretCreate {
  name: string
  value: string
  description?: string
  browser_domains?: string[]
  /** Give it to the organization (its owner or an admin only). */
  share_with_org?: boolean
}

export interface SecretUpdate {
  value?: string
  description?: string
  /** [] clears it */
  browser_domains?: string[]
}
