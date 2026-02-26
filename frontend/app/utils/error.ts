interface ApiError {
  data?: {
    detail?: {
      message?: string
      error?: { message?: string }
    }
  }
}

export function getErrorMessage(err: unknown, fallback: string): string {
  const e = err as ApiError
  return e?.data?.detail?.message
    ?? e?.data?.detail?.error?.message
    ?? fallback
}
