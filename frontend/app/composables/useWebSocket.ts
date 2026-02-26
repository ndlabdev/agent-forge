import type { RunEvent } from '~/types/run'

export function useWebSocket(runId: string) {
  const config = useRuntimeConfig()
  const events = ref<RunEvent[]>([])
  const isDone = ref(false)
  const isConnected = ref(false)

  const wsBase = config.public.apiBase.replace(/^http/, 'ws')
  let ws: WebSocket | null = null

  function connect() {
    const token = useCookie('access_token').value
    if (!token) return
    ws = new WebSocket(`${wsBase}/api/v1/runs/${runId}/ws?token=${token}`)

    ws.onopen = () => { isConnected.value = true }

    ws.onmessage = (e: MessageEvent) => {
      try {
        const event: RunEvent = JSON.parse(e.data as string)
        events.value.push(event)
        if (event.event === 'done') isDone.value = true
      } catch {
        // ignore malformed messages
      }
    }

    ws.onerror = () => {
      isConnected.value = false
      isDone.value = true
    }

    ws.onclose = () => {
      isConnected.value = false
    }
  }

  function disconnect() {
    ws?.close()
    ws = null
  }

  onMounted(connect)
  onUnmounted(disconnect)

  return { events, isDone, isConnected }
}
