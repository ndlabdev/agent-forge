export interface ApiResponse<T> {
  status: 'success'
  data: T
  meta?: {
    next_cursor?: string | null
    total?: number
    counts?: Record<string, number>
  }
}

export interface AuthTokens {
  access_token: string
}

export interface MessageResponse {
  status: string
  message: string
}
