/**
 * Documents for the artifact sandbox (docs/features/artifacts.md §5.2).
 *
 * Diagrams (Mermaid) and HTML artifacts are agent-written code. They run in
 * `<iframe sandbox="allow-scripts" srcdoc>`: an opaque origin, so no access to
 * this app's cookies, storage, DOM or API session; no forms, popups, modals,
 * downloads or top-level navigation. The CSP injected first in the document
 * blocks every network request — the only script source allowed besides
 * inline code is this app's own /vendor/ bundles. A page's own policies can
 * only narrow it (several policies intersect).
 *
 * Messages to the parent: {type: 'af-artifact', nonce, height?, svg?}. The
 * parent accepts only messages from that frame's window carrying its nonce,
 * and clamps the height.
 */

export const SANDBOX_MESSAGE = 'af-artifact'
export const MAX_FRAME_HEIGHT = 1600

function vendorBase(): string {
  const cdn = useRuntimeConfig().app.cdnURL
  return new URL('/vendor/', cdn || window.location.origin).href
}

export function sandboxCsp(): string {
  return [
    'default-src \'none\'',
    `script-src 'unsafe-inline' ${vendorBase()}`,
    'style-src \'unsafe-inline\'',
    'img-src data: blob:',
    'font-src data:',
    'connect-src \'none\'',
    'media-src \'none\'',
    'frame-src \'none\'',
    'worker-src \'none\'',
    'object-src \'none\'',
    'base-uri \'none\'',
    'form-action \'none\''
  ].join('; ')
}

/** JSON safe to embed in a <script> element (no `</script>` breakout). */
function scriptJson(value: unknown): string {
  return JSON.stringify(value)
    .replace(/</g, '\\u003c')
    .replace(/>/g, '\\u003e')
    .replace(new RegExp('\u2028', 'g'), '\\u2028')
    .replace(new RegExp('\u2029', 'g'), '\\u2029')
}

function head(): string {
  return '<!doctype html><html><head><meta charset="utf-8">'
    + `<meta http-equiv="Content-Security-Policy" content="${sandboxCsp()}">`
    + '<meta name="viewport" content="width=device-width, initial-scale=1">'
}

function reporter(nonce: string): string {
  const parent = scriptJson(window.location.origin)
  return `<script>(function(){var n=${scriptJson(nonce)},o=${parent},last=0;`
    + 'function send(extra){try{parent.postMessage(Object.assign({type:"af-artifact",nonce:n},extra||{}),o)}catch(e){}}'
    + 'function size(){var h=Math.ceil(document.documentElement.scrollHeight);if(h!==last){last=h;send({height:h})}}'
    + 'window.__afSend=send;addEventListener("load",size);'
    + 'if(window.ResizeObserver){new ResizeObserver(size).observe(document.documentElement)}setTimeout(size,50)})()</script>'
}

export function diagramDocument(code: string, nonce: string, dark: boolean): string {
  return head()
    + '<style>html,body{margin:0;background:transparent;font-family:system-ui,sans-serif}'
    + 'body{display:flex;justify-content:center;padding:8px}svg{max-width:100%;height:auto}'
    + `.err{color:${dark ? '#fca5a5' : '#b91c1c'};font-size:13px;white-space:pre-wrap}</style>`
    + reporter(nonce)
    + `<script src="${vendorBase()}mermaid/mermaid.min.js"></script>`
    + '</head><body><div id="out"></div><script>(function(){'
    + `var code=${scriptJson(code)},out=document.getElementById("out");`
    + 'if(!window.mermaid){out.className="err";out.textContent="Diagram renderer unavailable.";return}'
    + `mermaid.initialize({startOnLoad:false,securityLevel:"strict",theme:${dark ? '"dark"' : '"default"'}});`
    + 'mermaid.render("d",code).then(function(r){out.innerHTML=r.svg;window.__afSend({svg:r.svg})})'
    + '.catch(function(e){out.className="err";out.textContent="This diagram has a syntax error: "+String(e&&e.message||e).slice(0,300)})'
    + '})()</script></body></html>'
}

export function htmlDocument(html: string, nonce: string): string {
  // The page's own doctype would come after our <meta> — drop it; ours is first.
  const body = html.replace(/^\s*<!doctype[^>]*>/i, '')
  return head() + reporter(nonce) + '</head>' + body
}

/** A downloaded HTML artifact keeps the no-network policy when opened locally. */
export function htmlDownload(html: string): string {
  return head() + '</head>' + html.replace(/^\s*<!doctype[^>]*>/i, '')
}

export function newNonce(): string {
  const a = new Uint8Array(16)
  crypto.getRandomValues(a)
  return Array.from(a, b => b.toString(16).padStart(2, '0')).join('')
}
