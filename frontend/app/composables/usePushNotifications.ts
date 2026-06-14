/**
 * Browser Web Push opt-in. Registers the service worker, asks for permission
 * (must be triggered by a user gesture), subscribes via the Push API using the
 * server's VAPID public key, and registers/removes the subscription on the API.
 *
 * The app is SPA-only (ssr: false) so this always runs client-side.
 */

interface VapidKeyResponse {
  status: string
  data: { key: string }
}

/** Convert a base64url VAPID public key into the Uint8Array applicationServerKey. */
function urlBase64ToUint8Array(base64String: string): Uint8Array {
  const padding = '='.repeat((4 - (base64String.length % 4)) % 4)
  const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/')
  const raw = atob(base64)
  const output = new Uint8Array(raw.length)
  for (let i = 0; i < raw.length; i++) output[i] = raw.charCodeAt(i)
  return output
}

export function usePushNotifications() {
  const { api } = useApi()

  const isSupported = ref(false)
  const permission = ref<NotificationPermission>('default')
  const isSubscribed = ref(false)
  const isBusy = ref(false)

  onMounted(() => {
    isSupported.value
      = 'serviceWorker' in navigator
        && 'PushManager' in window
        && 'Notification' in window
    if (isSupported.value) {
      permission.value = Notification.permission
      void refresh()
    }
  })

  async function getRegistration(): Promise<ServiceWorkerRegistration> {
    const existing = await navigator.serviceWorker.getRegistration('/sw.js')
    if (existing) return existing
    return navigator.serviceWorker.register('/sw.js')
  }

  /** Sync isSubscribed with the actual browser state (e.g. on mount). */
  async function refresh(): Promise<void> {
    if (!isSupported.value) return
    try {
      const reg = await navigator.serviceWorker.getRegistration('/sw.js')
      const sub = reg ? await reg.pushManager.getSubscription() : null
      isSubscribed.value = !!sub
    } catch {
      isSubscribed.value = false
    }
  }

  async function subscribe(): Promise<boolean> {
    if (!isSupported.value || isBusy.value) return false
    isBusy.value = true
    try {
      permission.value = await Notification.requestPermission()
      if (permission.value !== 'granted') return false

      const { data } = await api<VapidKeyResponse>('/push/vapid-public-key')
      if (!data.key) throw new Error('Web Push is not configured on the server')

      const reg = await getRegistration()
      await navigator.serviceWorker.ready

      let sub = await reg.pushManager.getSubscription()
      if (!sub) {
        sub = await reg.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: urlBase64ToUint8Array(data.key) as BufferSource
        })
      }

      const json = sub.toJSON()
      await api('/push/subscribe', {
        method: 'POST',
        body: {
          endpoint: json.endpoint,
          keys: { p256dh: json.keys?.p256dh, auth: json.keys?.auth }
        }
      })
      isSubscribed.value = true
      return true
    } finally {
      isBusy.value = false
    }
  }

  async function unsubscribe(): Promise<void> {
    if (!isSupported.value || isBusy.value) return
    isBusy.value = true
    try {
      const reg = await navigator.serviceWorker.getRegistration('/sw.js')
      const sub = reg ? await reg.pushManager.getSubscription() : null
      if (sub) {
        const endpoint = sub.endpoint
        await sub.unsubscribe()
        await api('/push/subscribe', { method: 'DELETE', body: { endpoint } }).catch(() => {})
      }
      isSubscribed.value = false
    } finally {
      isBusy.value = false
    }
  }

  return { isSupported, permission, isSubscribed, isBusy, subscribe, unsubscribe, refresh }
}
