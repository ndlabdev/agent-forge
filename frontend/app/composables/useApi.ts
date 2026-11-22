// Called before there is a session (no access token, maybe no refresh cookie):
// sent as they are, never through a token refresh — which would fail with
// MISSING_TOKEN and log the person out ("Session expired") mid-sign-in.
// Includes finishing a sign-in with a 2FA code or backup code
// (/auth/2fa/verify, /auth/2fa/verify-backup) and a verification link
// opened while signed out.
const AUTH_ROUTES = [
  '/auth/login', '/auth/register', '/auth/refresh', '/auth/forgot-password', '/auth/reset-password',
  '/auth/2fa/verify', '/auth/verify-email'
]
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

/** HTTP status of a failed $fetch call (undefined: network error / timeout). */
export function errorStatus(err: unknown): number | undefined {
  if (err && typeof err === 'object') {
    const e = err as { status?: number, statusCode?: number, response?: { status?: number } }
    return e.status ?? e.statusCode ?? e.response?.status
  }
  return undefined
}

/**
 * The session is really over (expired, revoked, reused refresh token, no
 * cookie): only then log the user out. A 429, a 5xx or a network error is
 * temporary and must not cost them their session.
 */
export function isSessionEnded(err: unknown): boolean {
  return errorStatus(err) === 401
}

// Waits before retrying a refresh that failed for a temporary reason.
const REFRESH_RETRY_DELAYS_MS = [1000, 3000]
const MAX_RETRY_AFTER_MS = 15_000

function retryAfterMs(err: unknown): number | null {
  const header = (err as { response?: { headers?: Headers } })?.response?.headers?.get?.('retry-after')
  const seconds = header ? Number(header) : NaN
  return Number.isFinite(seconds) ? Math.min(seconds * 1000, MAX_RETRY_AFTER_MS) : null
}

const sleep = (ms: number) => new Promise(resolve => setTimeout(resolve, ms))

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

  function callRefresh() {
    return $fetch<{ data: { access_token: string } }>('/auth/refresh', {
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
  }

  /** Refresh with retries for temporary failures (429 → Retry-After, network / 5xx → backoff). */
  async function refreshWithRetry(): Promise<string> {
    for (let attempt = 0; ; attempt++) {
      try {
        const res = await callRefresh()
        setToken(res.data.access_token)
        return res.data.access_token
      } catch (err: unknown) {
        if (isSessionEnded(err) || attempt >= REFRESH_RETRY_DELAYS_MS.length) throw err
        const status = errorStatus(err)
        if (status !== undefined && status !== 429 && status < 500) throw err
        await sleep(status === 429 ? (retryAfterMs(err) ?? REFRESH_RETRY_DELAYS_MS[attempt]!) : REFRESH_RETRY_DELAYS_MS[attempt]!)
      }
    }
  }

  async function refreshToken(): Promise<string> {
    if (!refreshPromise) {
      refreshPromise = refreshWithRetry().finally(() => {
        refreshPromise = null
      })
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
      let newToken: string
      try {
        newToken = await refreshToken()
      } catch (refreshErr: unknown) {
        // Only an ended session logs out; a temporary failure (429, 5xx,
        // network) keeps the user signed in and surfaces as this call's error.
        if (!isSessionEnded(refreshErr)) throw refreshErr
        // forceLogout() is `: never` (always throws), but TS doesn't always
        // narrow across nested catch — guarantee Promise<T> with an explicit
        // throw. See PRODUCTION_AUDIT FE-3.
        forceLogout()
        throw new Error('unreachable')
      }
      return await (rawApi<T>(url, {
        ...options,
        headers: { ...options?.headers as Record<string, string>, ...getHeaders(newToken) }
      })) as T
    }
  }

  return { api, ensureToken }
}
