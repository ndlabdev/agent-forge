export interface UserOut {
  id: string
  email: string
  name: string | null
  tier: string
  credits: number
  active_org_id: string | null
  email_notifications: boolean
  email_digest: 'off' | 'daily' | 'weekly'
  email_report_frequency: 'off' | 'weekly' | 'monthly'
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
  email_notifications?: boolean
  email_digest?: 'off' | 'daily' | 'weekly'
  email_report_frequency?: 'off' | 'weekly' | 'monthly'
}

export interface ChangePasswordRequest {
  current_password: string
  new_password: string
}

export interface DeleteAccountRequest {
  password?: string
  confirmation: string
}
