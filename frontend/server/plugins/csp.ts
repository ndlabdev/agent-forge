import { randomBytes } from 'node:crypto'
import { buildCsp } from '../utils/cspPolicy'

/**
 * Content-Security-Policy for the pages rendered on request — the app
 * (docs/features/frontend-csp.md; the policy itself: utils/cspPolicy).
 *
 * Scripts run only from this origin (or the CDN) or with this response's nonce:
 * an injected <script> or inline event handler (XSS) doesn't execute. Network
 * requests only go to this origin and the API; frames only show this origin
 * (artifact sandboxes at /af-sandbox) and the widget's chat page (the Widget
 * tab's preview); the app can't be framed (clickjacking).
 * Inline styles stay allowed — Vue / Nuxt UI set style attributes.
 *
 * Development sends it as Report-Only (Vite / devtools inject scripts); a
 * production build enforces it. Prerendered pages get theirs as a <meta> with
 * script hashes when they are generated (nuxt.config).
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
    const policy = buildCsp({
      scriptSources: [`nonce-${nonce}`],
      apiBase: config.public.apiBase || '',
      cdnUrl: config.app.cdnURL || '',
      gaId: (config.public.gaId as string) || '',
      frameAncestors: true
    })
    setResponseHeader(event, import.meta.dev ? 'Content-Security-Policy-Report-Only' : 'Content-Security-Policy', policy)
  })
})
