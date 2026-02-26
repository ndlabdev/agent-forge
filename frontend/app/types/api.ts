export interface ApiResponse<T> {
  status: 'success'
  data: T
  meta?: { next_cursor?: string | null }
}

export interface AuthTokens {
  access_token: string
  refresh_token: string
}
