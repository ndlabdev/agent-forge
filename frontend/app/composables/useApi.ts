const AUTH_ROUTES = ['/auth/login', '/auth/register', '/auth/refresh', '/auth/forgot-password', '/auth/reset-password']
let refreshPromise: Promise<string> | null = null

function isTokenExpired(token: string): boolean {
  try {
    const payload = JSON.parse(atob(token.split('.')[1]!))
    return payload.exp * 1000 < Date.now() + 5000 // 5s buffer
  } catch {
    return true
  }
}

export function useApi() {
  const config = useRuntimeConfig()
  const requestHeaders = useRequestHeaders(['cookie'])

  function getToken(): string | null {
    return useState<string | null>('access-token', () => null).value
  }

  function setToken(token: string | null): void {
    useState<string | null>('access-token').value = token
  }

  function getHeaders(token?: string | null): Record<string, string> {
    const headers: Record<string, string> = {}

    if (import.meta.server && requestHeaders.cookie) {
      headers.cookie = requestHeaders.cookie
    }

    const t = token ?? getToken()
    if (t) headers.Authorization = `Bearer ${t}`

    return headers
  }

  function isAuthRoute(url: string): boolean {
    return AUTH_ROUTES.some(p => url.startsWith(p))
  }

  async function refreshToken(): Promise<string> {
    if (!refreshPromise) {
      refreshPromise = $fetch<{ data: { access_token: string } }>('/auth/refresh', {
        baseURL: config.public.apiBase,
        method: 'POST',
        credentials: 'include',
        headers: requestHeaders
      })
        .then((res) => {
          setToken(res.data.access_token)
          return res.data.access_token
        })
        .catch((err: unknown) => {
          refreshPromise = null
          throw err
        })
        .finally(() => { refreshPromise = null })
    }
    return refreshPromise
  }

  async function ensureToken(): Promise<string> {
    // If refresh is already in progress, wait for it
    if (refreshPromise) return refreshPromise

    const token = getToken()

    // No token or expired → refresh
    if (!token || isTokenExpired(token)) {
      return refreshToken()
    }

    return token
  }

  function forceLogout(): never {
    setToken(null)
    navigateTo('/login')
    throw new Error('Session expired')
  }

  const rawApi = $fetch.create({
    baseURL: config.public.apiBase,
    credentials: 'include'
  })

  async function api<T>(url: string, options?: Parameters<typeof rawApi>[1]): Promise<T> {
    if (isAuthRoute(url)) {
      return rawApi<T>(url, options)
    }

    try {
      const token = await ensureToken()
      return await rawApi<T>(url, {
        ...options,
        headers: { ...options?.headers as Record<string, string>, ...getHeaders(token) }
      })
    } catch (err: unknown) {
      const status = (err && typeof err === 'object' && 'status' in err) ? (err as { status: number }).status : undefined
      if (status !== 401) throw err

      // Token was valid but still got 401 (revoked?) → try refresh once more
      try {
        const newToken = await refreshToken()
        return await rawApi<T>(url, {
          ...options,
          headers: { ...options?.headers as Record<string, string>, ...getHeaders(newToken) }
        })
      } catch {
        forceLogout()
      }
    }
  }

  return { api, ensureToken }
}
