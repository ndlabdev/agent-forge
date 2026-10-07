import type { RunEvent } from '~/types/run'

const MAX_EVENTS = 1000

function useStreamWebSocket(wsPath: string) {
  const events = ref<RunEvent[]>([])
  const streamingText = ref('')
  const streamingStep = ref(0)
  // Run events are numbered (seq) and the server replays the run's log on
  // every (re)connect — skip what this client already has.
  let lastSeq = 0

  const { isDone, isConnected, markDone, close } = useWebSocketBase({
    path: wsPath,
    onMessage: (e: MessageEvent) => {
      try {
        const event: RunEvent = JSON.parse(e.data as string)
        if (typeof event.seq === 'number') {
          if (event.seq <= lastSeq) return
          lastSeq = event.seq
        }

        if (event.event === 'text_delta') {
          streamingText.value += (event.data.chunk as string) ?? ''
          return
        }

        if (event.event === 'step_start') {
          streamingText.value = ''
          streamingStep.value = (event.data.step as number) ?? 0
        }

        if (events.value.length >= MAX_EVENTS) {
          events.value = events.value.slice(-Math.floor(MAX_EVENTS / 2))
        }
        events.value.push(event)

        // A new artifact (or the end of the turn) — show it without a reload.
        if (event.event === 'artifact' || event.event === 'done') {
          appQueryClient()?.invalidateQueries({ queryKey: ['artifacts'] })
        }

        if (event.event === 'done') {
          streamingText.value = ''
          markDone()
        }
      } catch (err) {
        console.warn('[WS] Malformed message:', err)
      }
    }
  })

  return { events, isDone, isConnected, streamingText, streamingStep, close }
}

export function useRunWebSocket(runId: string) {
  return useStreamWebSocket(`/runs/${runId}/ws`)
}

export function useSandboxWebSocket(sandboxRunId: string) {
  return useStreamWebSocket(`/runs/sandbox/${sandboxRunId}/ws`)
}

export function useChatWebSocket(sessionId: string, runId: string) {
  return useStreamWebSocket(`/chat/sessions/${sessionId}/ws/${runId}`)
}
