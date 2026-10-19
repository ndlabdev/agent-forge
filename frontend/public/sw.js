/* AgentForge Web Push service worker.
 * Handles incoming push messages and notification clicks. Kept intentionally
 * minimal — no caching/offline behaviour, only push. */

self.addEventListener('push', (event) => {
  let payload = {}
  try {
    payload = event.data ? event.data.json() : {}
  } catch {
    payload = { title: 'AgentForge', body: event.data ? event.data.text() : '' }
  }

  const title = payload.title || 'AgentForge'
  const options = {
    body: payload.body || '',
    icon: '/icons/icon-192.png',
    badge: '/icons/badge-96.png',
    // Coalesce repeated notifications instead of stacking: per run for run
    // events, per approval request for approvals (older payloads have no tag).
    tag: payload.tag || payload.run_id || undefined,
    // Approvals block the run until the user acts — keep them on screen.
    requireInteraction: !!payload.require_interaction,
    data: { url: payload.url || '/dashboard' }
  }

  event.waitUntil(self.registration.showNotification(title, options))
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const url = (event.notification.data && event.notification.data.url) || '/dashboard'

  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((clientList) => {
      // Focus an existing tab if one is open; otherwise open a new one.
      for (const client of clientList) {
        if ('focus' in client) {
          client.focus()
          if ('navigate' in client) client.navigate(url)
          return undefined
        }
      }
      if (self.clients.openWindow) return self.clients.openWindow(url)
      return undefined
    })
  )
})
