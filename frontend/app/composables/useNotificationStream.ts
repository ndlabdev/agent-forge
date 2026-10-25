import { queryKeys } from '~/queries/keys'

interface NotificationStreamEvent {
  event: string
  data: {
    id: string
    title: string
    body: string
    event: string
    run_id: string | null
    /** Set when the run is a step of a multi-step agent's run. */
    pipeline_step?: number | null
    agent_id: string | null
    is_read: boolean
    created_at: string | null
  }
}

/**
 * Subscribes to the per-user `/notifications/ws` stream. The worker publishes a
 * `notification` event the moment an in-app notification is persisted (run
 * completed / failed / timed out), so the bell + list update instantly instead
 * of waiting for the background poll. Mount once at the app shell (default layout).
 */
export function useNotificationStream() {
  const queryClient = useQueryClient()
  const toast = useToast()

  const { close } = useWebSocketBase({
    path: '/notifications/ws',
    onMessage: (e: MessageEvent) => {
      try {
        const msg = JSON.parse(e.data as string) as NotificationStreamEvent
        if (msg.event !== 'notification') return

        // Server is the source of truth — invalidate so unread count + list
        // refetch with authoritative values (fires only on real events, not on a timer).
        queryClient.invalidateQueries({ queryKey: queryKeys.notifications.all })

        const n = msg.data
        // Each step finishes a run of its own: the page of the run they belong
        // to shows them as they go — a pop-up per step would bury it. They
        // stay in the bell.
        if (n.pipeline_step != null) return
        toast.add({
          title: n.title,
          description: n.body,
          color: n.event === 'error' || n.event === 'timeout' ? 'error' : 'success',
          actions: n.run_id
            // Neutral outline: on the toast's green or red, a coloured button doesn't read (AA).
            ? [{ label: 'View run', color: 'neutral' as const, variant: 'outline' as const, onClick: () => { navigateTo(`/runs/${n.run_id}`) } }]
            : undefined
        })
      } catch (err) {
        console.warn('[NotificationStream] Malformed message:', err)
      }
    }
  })

  return { close }
}
