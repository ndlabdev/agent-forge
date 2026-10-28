export interface UserOut {
  id: string
  email: string
  name: string | null
  /** How you show on public pages (Gallery listings, reviews); null → the default. */
  public_name: string | null
  /** What public pages show now: the public name, or first name and last initial. */
  shown_as: string
  tier: string
  credits: number
  active_org_id: string | null
  email_notifications: boolean
  email_digest: 'off' | 'daily' | 'weekly'
  email_report_frequency: 'off' | 'weekly' | 'monthly'
  /** IANA name; digests and reports go out at 9:00 in it. null: UTC. */
  timezone: string | null
  is_verified: boolean
  is_admin: boolean
  has_password: boolean
  totp_enabled: boolean
  oauth_provider: string | null
  oauth_providers: string[]
  avatar_url: string | null
  last_login_at: string | null
  created_at: string
}

export interface UserUpdate {
  name?: string | null
  /** "" goes back to the default. */
  public_name?: string
  email_notifications?: boolean
  email_digest?: 'off' | 'daily' | 'weekly'
  email_report_frequency?: 'off' | 'weekly' | 'monthly'
  timezone?: string
}

export interface ChangePasswordRequest {
  current_password: string
  new_password: string
}

export interface DeleteAccountRequest {
  password?: string
  confirmation: string
}
