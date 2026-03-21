// ── Discriminated union for WebSocket event payloads ────────
interface RunCompletedEvent {
  event: 'run_completed'
  data: {
    run_id: string
    variant_id: string
    task_index: number
    total_cost: number | null
    total_tokens: number | null
    duration_ms: number | null
    output_length: number | null
  }
}

interface TestCompletedEvent {
  event: 'test_completed'
  data: {
    status: string
    completed_runs: number
    total_runs: number
  }
}

interface TestFailedEvent {
  event: 'test_failed'
  data: {
    status: string
    error_message: string | null
  }
}

interface DoneEvent {
  event: 'done'
  data: Record<string, never>
}

export type ABTestWsEvent
  = RunCompletedEvent
    | TestCompletedEvent
    | TestFailedEvent
    | DoneEvent

// ── Composable ──────────────────────────────────────────────
// Must be called during setup() so lifecycle hooks register correctly.
// Supports connecting/reconnecting to different test IDs over time.
export function useABTestWebSocket(agentId: Ref<string>) {
  const queryClient = useQueryClient()
  const toast = useToast()

  const latestEvent = shallowRef<ABTestWsEvent | null>(null)
  const activeTestId = ref<string | null>(null)
  const isDone = ref(false)
  const isConnected = ref(false)

  let currentClose: (() => void) | null = null
  let invalidateTimer: ReturnType<typeof setTimeout> | null = null
  let stopWatchers: (() => void)[] = []

  function invalidateAll(): void {
    // Single prefix-based invalidation matches all, detail, and runs keys
    queryClient.invalidateQueries({ queryKey: ['ab-tests', agentId.value] })
  }

  // Debounce rapid run_completed events into a single invalidation
  function scheduleInvalidation(): void {
    if (invalidateTimer) return
    invalidateTimer = setTimeout(() => {
      invalidateTimer = null
      invalidateAll()
    }, 500)
  }

  function handleEvent(event: ABTestWsEvent): void {
    switch (event.event) {
      case 'run_completed':
        scheduleInvalidation()
        break

      case 'test_failed':
        toast.add({
          title: 'A/B test failed',
          description: event.data.error_message ?? 'Unknown error',
          color: 'error'
        })
        invalidateAll()
        break

      case 'test_completed':
        toast.add({
          title: 'A/B test completed',
          description: `${event.data.completed_runs}/${event.data.total_runs} runs finished`,
          color: 'success'
        })
        invalidateAll()
        break
    }
  }

  function connect(testId: string): void {
    if (activeTestId.value === testId) return

    // Clean up previous connection
    cleanup()

    activeTestId.value = testId
    isDone.value = false
    latestEvent.value = null

    const ws = useWebSocketBase({
      path: `/agents/${agentId.value}/ab-tests/${testId}/ws`,
      onMessage: (e: MessageEvent) => {
        try {
          const event: ABTestWsEvent = JSON.parse(e.data as string)
          latestEvent.value = event
          triggerRef(latestEvent)

          handleEvent(event)

          if (event.event === 'done') {
            ws.markDone()
            activeTestId.value = null
          }
        } catch (err) {
          console.warn('[AB-WS] Malformed message:', err)
        }
      }
    })

    currentClose = ws.close

    // Track watchers so they can be cleaned up on reconnect
    stopWatchers = [
      watch(ws.isDone, (val) => {
        isDone.value = val
      }),
      watch(ws.isConnected, (val) => {
        isConnected.value = val
      })
    ]
  }

  function cleanup(): void {
    stopWatchers.forEach(stop => stop())
    stopWatchers = []
    currentClose?.()
    currentClose = null
    if (invalidateTimer) {
      clearTimeout(invalidateTimer)
      invalidateTimer = null
    }
  }

  onUnmounted(cleanup)

  return { latestEvent, isDone, isConnected, activeTestId, connect, cleanup }
}
