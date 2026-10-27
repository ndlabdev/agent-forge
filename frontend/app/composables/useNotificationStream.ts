import type { ApiResponse } from '~/types/api'
import type { NotificationGroup, NotificationKinds, NotificationTone } from '~/types/notification'
import { queryKeys } from '~/queries/keys'

interface NotificationStreamEvent {
  event: string
  data: {
    id: string
    title: string
    body: string
    event: string
    /** Needs you, Runs, Updates or Account (backend core/notify.py). */
    group?: NotificationGroup
    tone?: NotificationTone
    run_id: string | null
    agent_id: string | null
    link?: string | null
    /** Set when the run is a step of a multi-step agent's run. */
    pipeline_step?: number | null
    is_read: boolean
    created_at: string | null
  }
}

const TOAST_COLOR: Record<NotificationTone, 'error' | 'warning' | 'success' | 'info' | 'neutral'> = {
  error: 'error', warning: 'warning', success: 'success', info: 'info', neutral: 'neutral'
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

  let opened = 0
  const { close } = useWebSocketBase({
    path: '/notifications/ws',
    // The per-user channel keeps no backlog: whatever came while the socket
    // was reconnecting (a token refresh, a restart) is fetched instead.
    onOpen: () => {
      if (opened++ > 0) queryClient.invalidateQueries({ queryKey: queryKeys.notifications.all })
    },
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
        // A pop-up for what needs you and for runs; updates and account
        // notices wait in the bell. A kind turned off doesn't pop up either.
        if (n.group && n.group !== 'needs' && n.group !== 'runs') return
        const kinds = queryClient.getQueryData<ApiResponse<NotificationKinds>>(queryKeys.notifications.kinds)
        if (kinds?.data.muted.includes(n.event)) return
        const link = n.link ?? (n.run_id ? `/runs/${n.run_id}` : null)
        toast.add({
          title: n.title,
          description: n.body,
          color: n.tone ? TOAST_COLOR[n.tone] : (n.event === 'error' || n.event === 'timeout' ? 'error' : 'success'),
          actions: link
            // Neutral outline: on the toast's colour, a coloured button doesn't read (AA).
            ? [{ label: 'Open', color: 'neutral' as const, variant: 'outline' as const, onClick: () => { navigateTo(link) } }]
            : undefined
        })
      } catch (err) {
        console.warn('[NotificationStream] Malformed message:', err)
      }
    }
  })

  return { close }
}
