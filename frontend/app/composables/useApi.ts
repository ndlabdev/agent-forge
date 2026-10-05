const AUTH_ROUTES = ['/auth/login', '/auth/register', '/auth/refresh', '/auth/forgot-password', '/auth/reset-password']
const FETCH_TIMEOUT_MS = 30_000
const REFRESH_TIMEOUT_MS = 10_000
let refreshPromise: Promise<string> | null = null

// Access token lives in Nuxt useState (request-scoped on server, in-memory on
// client) — deliberately NOT in a JS-readable cookie or localStorage to avoid
// XSS exfiltration. See PRODUCTION_AUDIT CRIT-SEC-2. The refresh token stays
// in an httpOnly cookie set by the backend; on page reload the access token
// is regained via /auth/refresh using that cookie.

/**
 * Build a fresh AbortSignal that aborts after `ms` milliseconds.
 *
 * `AbortSignal.timeout()` is single-use: once fired, the signal is permanently
 * aborted. It MUST be created per-request — sharing one across calls (e.g. by
 * putting it in `$fetch.create()` defaults) silently breaks every request
 * after the first timeout fires.
 */
function createTimeoutSignal(ms: number): AbortSignal {
  if (typeof AbortSignal !== 'undefined' && typeof AbortSignal.timeout === 'function') {
    return AbortSignal.timeout(ms)
  }
  // Fallback for runtimes without AbortSignal.timeout (Node < 17.3, older browsers).
  const controller = new AbortController()
  setTimeout(() => controller.abort(new DOMException('Timeout', 'TimeoutError')), ms)
  return controller.signal
}

/**
 * Combine multiple AbortSignals into one. The returned signal aborts as soon
 * as any input aborts. Used to layer a per-request timeout on top of a
 * caller-supplied cancellation signal.
 */
function combineSignals(...signals: (AbortSignal | undefined | null)[]): AbortSignal | undefined {
  const real = signals.filter((s): s is AbortSignal => !!s)
  if (real.length === 0) return undefined
  if (real.length === 1) return real[0]
  if (typeof AbortSignal.any === 'function') return AbortSignal.any(real)

  // Manual fallback for runtimes without AbortSignal.any
  const controller = new AbortController()
  for (const sig of real) {
    if (sig.aborted) {
      controller.abort(sig.reason)
      break
    }
    sig.addEventListener('abort', () => controller.abort(sig.reason), { once: true })
  }
  return controller.signal
}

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
  const accessToken = useState<string | null>('access-token', () => null)

  function getToken(): string | null {
    return accessToken.value
  }

  function setToken(token: string | null): void {
    accessToken.value = token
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
        headers: {
          ...requestHeaders,
          // CSRF guard required by the cookie-based refresh path. Cross-site
          // form submissions cannot set custom headers, so this proves the
          // request came from same-origin JS. See PRODUCTION_AUDIT SEC-H7.
          'X-Requested-With': 'fetch'
        },
        // Fresh signal each call — never share AbortSignal.timeout() across requests
        signal: createTimeoutSignal(REFRESH_TIMEOUT_MS)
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
    credentials: 'include',
    onRequest({ options }) {
      // Always attach a fresh per-request timeout signal. If the caller passed
      // their own signal (e.g. for user cancellation), combine both so the
      // request aborts on whichever fires first.
      const timeout = createTimeoutSignal(FETCH_TIMEOUT_MS)
      const callerSignal = options.signal as AbortSignal | undefined
      options.signal = combineSignals(callerSignal, timeout)
    }
  })

  async function api<T>(url: string, options?: Parameters<typeof rawApi>[1]): Promise<T> {
    if (isAuthRoute(url)) {
      return rawApi<T>(url, options) as Promise<T>
    }

    try {
      const token = await ensureToken()
      return await (rawApi<T>(url, {
        ...options,
        headers: { ...options?.headers as Record<string, string>, ...getHeaders(token) }
      })) as T
    } catch (err: unknown) {
      const status = (err && typeof err === 'object' && 'status' in err) ? (err as { status: number }).status : undefined
      if (status !== 401) throw err

      // Token was valid but still got 401 (revoked?) → try refresh once more
      try {
        const newToken = await refreshToken()
        return await (rawApi<T>(url, {
          ...options,
          headers: { ...options?.headers as Record<string, string>, ...getHeaders(newToken) }
        })) as T
      } catch {
        // forceLogout() is `: never` (always throws), but TS doesn't always
        // narrow across nested catch — guarantee Promise<T> with an explicit
        // throw. See PRODUCTION_AUDIT FE-3.
        forceLogout()
        throw new Error('unreachable')
      }
    }
  }

  return { api, ensureToken }
}
