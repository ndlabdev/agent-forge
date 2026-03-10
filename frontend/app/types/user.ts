export interface UserOut {
  id: string
  email: string
  name: string | null
  tier: string
  credits: number
  active_org_id: string | null
  is_verified: boolean
  oauth_provider: string | null
  last_login_at: string | null
  created_at: string
}

export interface UserUpdate {
  name: string | null
}

export interface ChangePasswordRequest {
  current_password: string
  new_password: string
}

export interface DeleteAccountRequest {
  password?: string
  confirmation: string
}
