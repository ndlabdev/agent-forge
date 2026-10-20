// The Content-Security-Policy, built in one place for both ways a page is
// served (docs/features/frontend-csp.md):
//  - rendered on request (the app): a fresh nonce per response, sent as a
//    header by server/plugins/csp.ts;
//  - prerendered (landing, /pricing, legal): the hashes of its inline scripts,
//    written into a <meta> when the page is generated (nuxt.config prerender
//    hook) — a static file has no response to carry a per-request header.
// A visitor who lands on a prerendered page goes on into the app without a
// reload, so that page's policy stays in force there too: both must allow
// the same things. Pure (no Nitro globals) so nuxt.config can import it.

import { createHash } from 'node:crypto'

/** sha256 of `document.head.removeChild(document.querySelector('[data-nuxt-ui-colors]'))`, which Nuxt UI runs on the client. */
export const NUXT_UI_COLORS_SCRIPT = 'sha256-tYCcUbFfjZ9QESuTWESGWrFg2SmiEdyD2MYUfRWUgK0='

const GA_SCRIPT = 'https://www.googletagmanager.com'
const GA_CONNECT = 'https://*.google-analytics.com https://*.analytics.google.com https://*.googletagmanager.com'

function origin(url: string): string {
  try {
    const u = new URL(url)
    return u.protocol.startsWith('http') ? u.origin : ''
  } catch {
    return ''
  }
}

export interface CspOptions {
  /** 'nonce-…' for a rendered page, or the 'sha256-…' of each inline script of a prerendered one. */
  scriptSources: string[]
  apiBase: string
  cdnUrl: string
  gaId: string
  /** false for a <meta> policy: browsers ignore frame-ancestors there (it is sent as a header instead). */
  frameAncestors: boolean
}

export function buildCsp(o: CspOptions): string {
  const cdn = origin(o.cdnUrl)
  const api = origin(o.apiBase)
  const apiWs = api ? api.replace(/^http/, 'ws') : ''
  // The widget's chat page, for the Widget tab's preview (only that path); same origin: 'self' covers it
  const widget = api ? `${o.apiBase.replace(/\/+$/, '')}/widget/embed/` : ''
  // Google Analytics, only when configured — it loads after consent, on public pages (app/utils/analytics)
  const ga = o.gaId ? { script: GA_SCRIPT, connect: GA_CONNECT } : { script: '', connect: '' }
  return [
    `default-src 'self'`,
    // + one fixed inline script Nuxt UI adds on the client (removes its server colour style);
    // 'wasm-unsafe-eval' lets the code highlighter (Shiki) compile WebAssembly — not JS eval
    `script-src 'self' ${o.scriptSources.map(s => `'${s}'`).join(' ')} '${NUXT_UI_COLORS_SCRIPT}' 'wasm-unsafe-eval' ${cdn} ${ga.script}`,
    `style-src 'self' 'unsafe-inline' ${cdn}`,
    // https: — avatars (Google / GitHub), images in agent answers; blob: — files fetched with auth
    `img-src 'self' data: blob: https: ${cdn}`,
    `font-src 'self' data: ${cdn}`,
    `connect-src 'self' ${api} ${apiWs} ${ga.connect}`,
    `media-src 'self' blob: data:`,
    `frame-src 'self' ${widget}`,
    `worker-src 'self'`,
    `manifest-src 'self'`,
    `object-src 'none'`,
    `base-uri 'self'`,
    `form-action 'self'`,
    o.frameAncestors ? `frame-ancestors 'none'` : ''
  ].map(d => d.replace(/\s+/g, ' ').trim()).filter(Boolean).join('; ')
}

/** Inline scripts the browser runs (no src; JS, not a JSON or JSON-LD data block). */
const INLINE_SCRIPT = /<script(?![^>]*\ssrc=)([^>]*)>([\s\S]*?)<\/script>/g
const DATA_TYPE = /\stype=["']?application\/(?:ld\+)?json/i

/**
 * A prerendered page with its policy as the first thing in <head>: the hash of
 * every inline script it runs. The nonces left from rendering are dropped —
 * fixed in a file, they would be the same for every visitor.
 */
export function withMetaCsp(html: string, o: Omit<CspOptions, 'scriptSources' | 'frameAncestors'>): string {
  const page = html.replace(/(<script[^>]*?)\snonce="[^"]*"/g, '$1')
  const hashes = new Set<string>()
  for (const [, attrs, body] of page.matchAll(INLINE_SCRIPT)) {
    if (DATA_TYPE.test(attrs ?? '') || !body?.trim()) continue
    hashes.add(`sha256-${createHash('sha256').update(body).digest('base64')}`)
  }
  const policy = buildCsp({ ...o, scriptSources: [...hashes], frameAncestors: false })
  return page.replace(/<head([^>]*)>/, `<head$1><meta http-equiv="Content-Security-Policy" content="${policy}">`)
}
