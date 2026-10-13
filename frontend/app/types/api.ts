export interface ApiResponse<T> {
  status: 'success'
  data: T
  meta?: {
    next_cursor?: string | null
    total?: number
    counts?: Record<string, number>
    /** Version history: what the agent as it is now changed against its newest version. */
    current_changed?: string[] | null
  }
}

export interface AuthTokens {
  access_token: string
}

export interface TwoFactorChallenge {
  requires_2fa: true
  session_token: string
}

export interface TwoFactorSetupData {
  secret: string
  otpauth_url: string
  qr_code: string
}

export interface TwoFactorBackupCodesData {
  backup_codes: string[]
}

export interface MessageResponse {
  status: string
  message: string
}
