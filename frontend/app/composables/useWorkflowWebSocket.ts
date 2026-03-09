import type { WorkflowRunEvent } from '~/types/workflow'

export function useWorkflowWebSocket(workflowRunId: string) {
  const events = ref<WorkflowRunEvent[]>([])

  const { isDone, isConnected, markDone, close } = useWebSocketBase({
    path: `/workflow-runs/${workflowRunId}/ws`,
    onMessage: (e: MessageEvent) => {
      try {
        const event: WorkflowRunEvent = JSON.parse(e.data as string)
        events.value.push(event)
        if (event.event === 'done') {
          markDone()
        }
      } catch (err) {
        console.warn('[WS] Malformed message:', err)
      }
    }
  })

  return { events, isDone, isConnected, close }
}
