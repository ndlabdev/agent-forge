# Content-Security-Policy for the frontend

> Status: **Implemented** · 2026-10-05 · `frontend/server/plugins/csp.ts`, `frontend/server/routes/af-sandbox.get.ts`

## Why

The app renders a lot of untrusted content (agent answers, documents, agent-made charts, MCP / A2A input). The
existing DOMPurify filtering and sandboxes are the first layer; the CSP is the second: if an XSS bug slips in
anywhere, injected scripts still **don't run** and can't send data out.

## The policy (app pages)

Built by `buildCsp` (`server/utils/cspPolicy.ts`) and sent by a Nitro plugin on every page render (`render:html`), with **a new nonce per response** added to every
`<script>` Nuxt emits:

| Directive | Value | Reason |
|---|---|---|
| `script-src` | `'self' 'nonce-…' 'sha256-tYCc…' 'wasm-unsafe-eval'` (+ CDN) | only the app's own bundles / scripts with this response's nonce; the hash allows exactly the one inline script Nuxt UI adds on the client; `wasm-unsafe-eval` lets Shiki compile WebAssembly (it does **not** allow JS `eval`) |
| `style-src` | `'self' 'unsafe-inline'` | Vue / Nuxt UI set style attributes |
| `img-src` | `'self' data: blob: https:` | Google / GitHub avatars, images in agent answers, files fetched with auth (blob:) |
| `connect-src` | `'self'` + API origin (http + ws) | API, WebSocket; nothing else |
| `frame-src` | `'self'` + `<apiBase>/widget/embed/` | the artifact sandbox (`/af-sandbox`), and the widget's chat page for the Widget tab's preview — that path only, not the rest of the API. Set in the header and in the `<meta>` of `nuxt.config.ts` (the meta one is enforced in development too) |
| `frame-ancestors` | `'none'` | the app can't be framed (clickjacking); the chat widget is served by the backend, not affected |
| `object-src` / `base-uri` / `form-action` | `'none'` / `'self'` / `'self'` | |

Development sends it as **Report-Only** (Vite / devtools inject their own scripts); a production build **enforces** it.

## The public pages (prerendered)

`/`, `/pricing`, `/privacy` and `/terms` are generated at build time and served as static files, so there is no
response to carry a per-request nonce. When each page is generated (`nitro.hooks['prerender:generate']` in
`nuxt.config.ts`), `withMetaCsp` (`server/utils/cspPolicy.ts`):

- drops the nonces left from rendering (fixed in a file, they would be the same for every visitor);
- hashes every inline script the browser runs (not the JSON / JSON-LD data blocks);
- writes the policy as the first `<meta>` of `<head>`: **the same policy as the app's**, built by the same `buildCsp`,
  with hashes in place of the nonce. It has to be the same: a visitor who lands here goes on into the app (sign in,
  dashboard) without a reload, and this page's policy stays in force.

`frame-ancestors` is ignored in a `<meta>`, so these pages send it as a header (`content-security-policy:
frame-ancestors 'none'` and `x-frame-options: DENY`, from `routeRules`). `scripts/check_public_pages.py` fails on
any CSP violation on these pages.

## What had to change for it

| Problem found | Fix |
|---|---|
| Icons were fetched from `api.iconify.design` on every page (third-party request; blocked by `connect-src`) | `@nuxt/icon`: `provider: 'server'`, `fallbackToApi: false`, bundled into the client (`clientBundle.scan`), served at `/_nuxt_icon` (outside `/api/*`, which the production proxy sends to the backend); the only `heroicons` icon swapped for `lucide` |
| Artifact sandboxes used `srcdoc`, which **inherits the page's CSP** → the inline scripts of diagrams / agent-made HTML (including `onclick=`) would be blocked | Sandboxes load **`/af-sandbox`**: a loader with its own policy (inline scripts allowed, `connect-src 'none'`, scripts only from `/vendor/`), framed with `sandbox="allow-scripts"` (opaque origin), receives the content via `postMessage` and writes it in — the MCP Apps "sandbox proxy" pattern |
| Nuxt UI adds an inline script on the client without a nonce | allowed by its exact sha256 |
| Shiki (code blocks on /developers) compiles WebAssembly | `'wasm-unsafe-eval'` |
| Adding `server/` made Nitro type `$fetch` → `useApi` no longer type-checked | casts in `useApi` |

## Tests (production build, policy enforced)

- 11 pages (dashboard, agents, agent + chat, runs, run with artifacts, settings, billing, developers, analytics,
  marketplace): **0 violations** from the app; 0 requests to iconify.
- XSS injected into the live page: `<img onerror>`, a `<script>` without a nonce, a `javascript:` link → **blocked**;
  `eval` / `new Function` → blocked (checked on a plain page — DevTools-injected code is exempt from CSP and isn't a valid measurement).
- Real chat turn: WebSocket, live artifacts, Mermaid diagram in the sandbox → work.
- Artifact attack suite (A1–A7, [artifacts-test-cases.md](artifacts-test-cases.md)) → all still blocked; 0 requests out.

## Notes

- `img-src https:` is intentionally broad (avatars, answer images). Agent-made **documents** don't render images at all.
- If a CDN is configured (`NUXT_PUBLIC_CDN_URL`), its origin is added to script / style / img / font.
- To check a new feature: run it in dev and watch the console for `[Report Only]` CSP messages — they become errors in production.
