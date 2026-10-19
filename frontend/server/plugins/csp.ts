import { randomBytes } from 'node:crypto'

// sha256 of `document.head.removeChild(document.querySelector('[data-nuxt-ui-colors]'))`
const NUXT_UI_COLORS_SCRIPT = 'sha256-tYCcUbFfjZ9QESuTWESGWrFg2SmiEdyD2MYUfRWUgK0='

/**
 * Content-Security-Policy for the app pages (docs/features/frontend-csp.md).
 *
 * Scripts run only from this origin (or the CDN) or with this response's nonce:
 * an injected <script> or inline event handler (XSS) doesn't execute. Network
 * requests only go to this origin and the API; frames only show this origin
 * (artifact sandboxes at /af-sandbox) and the widget's chat page (the Widget
 * tab's preview); the app can't be framed (clickjacking).
 * Inline styles stay allowed — Vue / Nuxt UI set style attributes.
 *
 * Development sends it as Report-Only (Vite / devtools inject scripts); a
 * production build enforces it.
 */
export default defineNitroPlugin((nitroApp) => {
  nitroApp.hooks.hook('render:html', (html, { event }) => {
    const nonce = randomBytes(16).toString('base64')
    const addNonce = (chunk: string) => chunk.replace(/<script(?![^>]*\snonce=)/g, `<script nonce="${nonce}"`)
    html.head = html.head.map(addNonce)
    html.bodyPrepend = html.bodyPrepend.map(addNonce)
    html.body = html.body.map(addNonce)
    html.bodyAppend = html.bodyAppend.map(addNonce)

    const config = useRuntimeConfig(event)
    const cdn = originOf(config.app.cdnURL || '')
    const api = originOf(config.public.apiBase || '')
    const apiWs = api ? api.replace(/^http/, 'ws') : ''
    // Google Analytics, only when configured — it loads after consent, on public pages (utils/analytics)
    const ga = config.public.gaId ? { script: 'https://www.googletagmanager.com', connect: 'https://*.google-analytics.com https://*.analytics.google.com https://*.googletagmanager.com' } : { script: '', connect: '' }
    const policy = [
      `default-src 'self'`,
      // + one fixed inline script Nuxt UI adds on the client (removes its server colour style);
      // 'wasm-unsafe-eval' lets the code highlighter (Shiki) compile WebAssembly — not JS eval
      `script-src 'self' 'nonce-${nonce}' '${NUXT_UI_COLORS_SCRIPT}' 'wasm-unsafe-eval' ${cdn} ${ga.script}`,
      `style-src 'self' 'unsafe-inline' ${cdn}`,
      // https: — avatars (Google / GitHub), images in agent answers; blob: — files fetched with auth
      `img-src 'self' data: blob: https: ${cdn}`,
      `font-src 'self' data: ${cdn}`,
      `connect-src 'self' ${api} ${apiWs} ${ga.connect}`,
      `media-src 'self' blob: data:`,
      // + the widget's chat page, for the Widget tab's preview (only that path)
      `frame-src 'self' ${widgetEmbedSource(config.public.apiBase || '')}`,
      `worker-src 'self'`,
      `manifest-src 'self'`,
      `object-src 'none'`,
      `base-uri 'self'`,
      `form-action 'self'`,
      `frame-ancestors 'none'`
    ].map(d => d.replace(/\s+/g, ' ').trim()).join('; ')
    setResponseHeader(event, import.meta.dev ? 'Content-Security-Policy-Report-Only' : 'Content-Security-Policy', policy)
  })
})
