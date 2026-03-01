export interface UserOut {
  id: string
  email: string
  name: string | null
  tier: string
  credits: number
  is_verified: boolean
  created_at: string
}

export interface UserUpdate {
  name: string | null
}

export interface ChangePasswordRequest {
  current_password: string
  new_password: string
}

export interface MessageResponse {
  status: string
  message: string
}
