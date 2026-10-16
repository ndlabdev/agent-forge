import type { H3Event } from 'h3'

/** Origin of an absolute URL, '' for a relative one. */
export function originOf(url: string): string {
  try {
    const u = new URL(url)
    return u.protocol.startsWith('http') ? u.origin : ''
  } catch {
    return ''
  }
}

/** This request's own origin — used where 'self' doesn't work (sandboxed, opaque-origin frames). */
export function requestOrigin(event: H3Event): string {
  const proto = getRequestHeader(event, 'x-forwarded-proto')?.split(',')[0]?.trim() || getRequestProtocol(event)
  const host = getRequestHeader(event, 'x-forwarded-host')?.split(',')[0]?.trim() || getRequestHost(event)
  return `${proto}://${host}`
}

/**
 * The widget's chat page on the API (`<apiBase>/widget/embed/`), for the
 * Widget tab's preview — only that path, not the whole API origin. Empty when
 * apiBase is relative (same origin: 'self' covers it).
 */
export function widgetEmbedSource(apiBase: string): string {
  return originOf(apiBase) ? `${apiBase.replace(/\/+$/, '')}/widget/embed/` : ''
}
