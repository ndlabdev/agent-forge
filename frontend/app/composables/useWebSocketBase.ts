const MAX_RETRIES = 3
const BASE_DELAY = 1000

interface WebSocketBaseOptions {
  path: string
  onMessage: (event: MessageEvent) => void
  onDone?: () => void
  /** Each time it (re)connects: what was published while it wasn't is not replayed. */
  onOpen?: () => void
}

export function useWebSocketBase(options: WebSocketBaseOptions) {
  const config = useRuntimeConfig()
  const { ensureToken } = useApi()
  const isDone = ref(false)
  const isConnected = ref(false)

  const wsBase = config.public.apiBase.replace(/^http/, 'ws')
  let ws: WebSocket | null = null
  let retries = 0
  let retryTimer: ReturnType<typeof setTimeout> | null = null

  async function connect() {
    if (isDone.value) return
    const token = await ensureToken().catch(() => null)
    if (!token || isDone.value) return // Re-check after async gap (component may have unmounted)

    // Pass the JWT through Sec-WebSocket-Protocol instead of the URL query so
    // the token never lands in proxy/server access logs or browser referer.
    // The backend extracts a "bearer.<JWT>" subprotocol; see _extract_ws_token
    // and PRODUCTION_AUDIT FE-2.
    ws = new WebSocket(`${wsBase}${options.path}`, [`bearer.${token}`])

    ws.onopen = () => {
      isConnected.value = true
      retries = 0
      options.onOpen?.()
    }

    ws.onmessage = (e: MessageEvent) => {
      options.onMessage(e)
    }

    ws.onerror = () => {
      isConnected.value = false
    }

    ws.onclose = (e: CloseEvent) => {
      isConnected.value = false
      ws = null

      // Don't reconnect if done, manually closed, or auth error
      if (isDone.value || e.code === 1000 || e.code >= 4400) return

      // Auto-reconnect with exponential backoff
      if (retries < MAX_RETRIES) {
        const delay = BASE_DELAY * Math.pow(2, retries)
        retries++
        retryTimer = setTimeout(connect, delay)
      }
    }
  }

  function markDone() {
    isDone.value = true
    options.onDone?.()
  }

  function close() {
    isDone.value = true // Prevent connect() from running after close (e.g., pending nextTick)
    if (retryTimer) {
      clearTimeout(retryTimer)
      retryTimer = null
    }
    ws?.close(1000)
    ws = null
  }

  // Connect immediately (safe: WebSocket is client-only, ensureToken is async)
  // Using nextTick ensures setup() completes before connect runs
  if (import.meta.client) {
    nextTick(connect)
  }
  onUnmounted(close)

  return { isDone, isConnected, markDone, close }
}
