import type { RunEvent } from '~/types/run'

const MAX_RETRIES = 3
const BASE_DELAY = 1000

export function useRunWebSocket(runId: string) {
  const config = useRuntimeConfig()
  const { ensureToken } = useApi()
  const events = ref<RunEvent[]>([])
  const isDone = ref(false)
  const isConnected = ref(false)
  const streamingText = ref('')
  const streamingStep = ref(0)

  const wsBase = config.public.apiBase.replace(/^http/, 'ws')
  let ws: WebSocket | null = null
  let retries = 0
  let retryTimer: ReturnType<typeof setTimeout> | null = null

  async function connect() {
    if (isDone.value) return
    const token = await ensureToken().catch(() => null)
    if (!token) return

    ws = new WebSocket(`${wsBase}/runs/${runId}/ws?token=${token}`)

    ws.onopen = () => {
      isConnected.value = true
      retries = 0
    }

    ws.onmessage = (e: MessageEvent) => {
      try {
        const event: RunEvent = JSON.parse(e.data as string)

        if (event.event === 'text_delta') {
          streamingText.value += (event.data.chunk as string) ?? ''
          return
        }

        if (event.event === 'step_start') {
          streamingText.value = ''
          streamingStep.value = (event.data.step as number) ?? 0
        }

        events.value.push(event)

        if (event.event === 'done') {
          streamingText.value = ''
          isDone.value = true
        }
      } catch (err) {
        console.warn('[WS] Malformed message:', err)
      }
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

  function close() {
    if (retryTimer) {
      clearTimeout(retryTimer)
      retryTimer = null
    }
    ws?.close(1000)
    ws = null
  }

  onMounted(connect)
  onUnmounted(close)

  return { events, isDone, isConnected, streamingText, streamingStep, close }
}
