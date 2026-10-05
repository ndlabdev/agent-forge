/**
 * Loader for artifact sandboxes (diagrams, agent-made HTML).
 *
 * The app page's CSP would be inherited by a srcdoc frame and block the
 * content's inline scripts. This document has its own policy instead: inline
 * scripts allowed, nothing else — no network at all except this app's
 * /vendor/ bundles. It is framed with sandbox="allow-scripts" (opaque origin:
 * no cookies, storage or access to the app), receives the content once from
 * its parent and writes it in. (The MCP Apps "sandbox proxy" pattern.)
 */
export default defineEventHandler((event) => {
  const cdn = originOf(useRuntimeConfig(event).app.cdnURL || '')
  const vendor = `${cdn || requestOrigin(event)}/vendor/`
  setResponseHeaders(event, {
    'Content-Type': 'text/html; charset=utf-8',
    'Content-Security-Policy': [
      `default-src 'none'`,
      `script-src 'unsafe-inline' ${vendor}`,
      `style-src 'unsafe-inline'`,
      `img-src data: blob:`,
      `font-src data:`,
      `connect-src 'none'`,
      `media-src 'none'`,
      `frame-src 'none'`,
      `worker-src 'none'`,
      `object-src 'none'`,
      `base-uri 'none'`,
      `form-action 'none'`,
      `frame-ancestors 'self'`
    ].join('; '),
    'X-Content-Type-Options': 'nosniff',
    'Referrer-Policy': 'no-referrer',
    'Cache-Control': 'public, max-age=3600'
  })
  return `<!doctype html><html><head><meta charset="utf-8"></head><body><script>
(function () {
  function onMessage(e) {
    var d = e.data;
    if (e.source !== parent || !d || d.type !== 'af-sandbox-render' || typeof d.html !== 'string') return;
    removeEventListener('message', onMessage);
    document.open(); document.write(d.html); document.close();
  }
  addEventListener('message', onMessage);
  parent.postMessage({ type: 'af-sandbox-ready' }, '*');
})();
</script></body></html>`
})
