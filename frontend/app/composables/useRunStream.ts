import type { RunEvent } from '~/types/events'

export function useRunStream(runId: string) {
  const auth = useAuthStore()
  const config = useRuntimeConfig()
  const events = ref<RunEvent[]>([])
  const isDone = ref(false)
  const isConnected = ref(false)

  const wsBase = config.public.apiBase.replace(/^http/, 'ws')
  let ws: WebSocket | null = null

  function connect() {
    if (!auth.accessToken) return
    ws = new WebSocket(`${wsBase}/api/v1/runs/${runId}/ws?token=${auth.accessToken}`)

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
