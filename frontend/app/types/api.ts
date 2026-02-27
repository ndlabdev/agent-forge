export interface ApiResponse<T> {
  status: 'success'
  data: T
  meta?: {
    next_cursor?: string | null
    counts?: Record<string, number>
  }
}

export interface AuthTokens {
  access_token: string
}
