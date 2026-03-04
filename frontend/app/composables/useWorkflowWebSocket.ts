import type { WorkflowRunEvent } from '~/types/workflow'

const MAX_RETRIES = 3
const BASE_DELAY = 1000

export function useWorkflowWebSocket(workflowRunId: string) {
  const config = useRuntimeConfig()
  const { ensureToken } = useApi()
  const events = ref<WorkflowRunEvent[]>([])
  const isDone = ref(false)
  const isConnected = ref(false)

  const wsBase = config.public.apiBase.replace(/^http/, 'ws')
  let ws: WebSocket | null = null
  let retries = 0
  let retryTimer: ReturnType<typeof setTimeout> | null = null

  async function connect() {
    if (isDone.value) return
    const token = await ensureToken().catch(() => null)
    if (!token) return

    ws = new WebSocket(`${wsBase}/workflow-runs/${workflowRunId}/ws?token=${token}`)

    ws.onopen = () => {
      isConnected.value = true
      retries = 0
    }

    ws.onmessage = (e: MessageEvent) => {
      try {
        const event: WorkflowRunEvent = JSON.parse(e.data as string)
        events.value.push(event)
        if (event.event === 'done') {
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

      if (isDone.value || e.code === 1000 || e.code >= 4400) return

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

  return { events, isDone, isConnected, close }
}
