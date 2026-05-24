# Embed Widget

## 1. Purpose

The **Embed Widget** turns any agent into a drop-in chat experience that ships
on third-party websites with a single `<script>` tag. It is the lightest-weight
distribution channel AgentForge offers: no SDK, no React/Vue dependency, no
backend wiring on the host site. The host page loads a small loader script
served from the AgentForge API, and the loader injects a floating chat bubble
that opens an iframe pointing back at the AgentForge embed page. End users on
the host site can chat with the agent without ever signing in, while the
conversation is invisibly authenticated by a per-agent **widget key**.

Typical use cases:

- A SaaS landing page wires its support agent into a "Talk to us" bubble.
- A docs site exposes a knowledge-base-backed Q&A agent on every page.
- An e-commerce store embeds a product-recommendation agent in its checkout
  flow.

The owner remains in full control: chat traffic is billed to the owner's
account, every conversation creates a normal `Run` row (so analytics, logs and
audit work unchanged), and a domain allowlist plus per-widget rate limits keep
the embed from being scraped onto unrelated sites.

## 2. Data model

Widgets are stored in `backend/app/models/agent_widget.py:12` as the
`agent_widgets` table. Each agent can have at most one widget (enforced
indirectly by the upsert logic in
`backend/app/api/v1/widgets.py:82`).

| Field | Type | Default | Purpose |
| --- | --- | --- | --- |
| `id` | `String` (UUID) | generated | Primary key. |
| `agent_id` | FK `agents.id` ON DELETE CASCADE | — | Agent exposed by this widget. |
| `user_id` | FK `users.id` ON DELETE CASCADE | — | Owner account (billed for runs). |
| `widget_key` | `String`, unique | `secrets.token_urlsafe(32)` | Public identifier used in the `<script>` tag. Per-widget unique, indexed. |
| `is_active` | `Boolean` | `true` | Kill switch — when `false`, public endpoints return 404. |
| `allowed_domains` | `JSONB` (list of host strings) | `[]` | Origin allowlist. See §6. |
| `config` | `JSONB` | `{}` | Visual + behavioral config, validated by `WidgetConfig`. See below. |
| `total_conversations` | `Integer` | `0` | Counter incremented on every accepted chat. |
| `last_conversation_at` | `TIMESTAMP` (nullable) | `NULL` | Updated atomically with the counter. |
| `created_at` / `updated_at` | `TIMESTAMP` | `now()` | Audit timestamps. |

Three indexes back the hot paths: `(agent_id, user_id)` for management lookups,
a unique index on `widget_key` for the public endpoints, and a partial index
`(widget_key) WHERE is_active = true` so the public path skips disabled rows.

The `config` JSONB column is shaped by `WidgetConfig` in
`backend/app/schemas/widget.py:13`:

| Key | Type | Default | Notes |
| --- | --- | --- | --- |
| `primary_color` | hex string | `#6366f1` | Validated by regex; matches `#RGB`, `#RRGGBB`, `#RRGGBBAA`. |
| `position` | `"bottom-right" \| "bottom-left"` | `bottom-right` | Bubble corner. |
| `welcome_message` | string ≤ 500 chars | `"Hi! How can I help you?"` | First bot message. |
| `placeholder_text` | string ≤ 200 chars | `"Type a message..."` | Input placeholder. |
| `title` | string ≤ 100 chars | `"Chat"` | Header label. |
| `logo_url` | string ≤ 2048 chars | `null` | Optional brand image. |

`WidgetConfig` is replaced wholesale on PATCH — clients must send the full
object, not a partial. This keeps the JSONB shape predictable for the embed
page renderer.

## 3. Provisioning

Widgets are created and rotated through authenticated management endpoints
mounted under `/api/v1/agents/{agent_id}/widget`.

- **POST /agents/{id}/widget** (`backend/app/api/v1/widgets.py:82`) — upsert.
  Resolves the owned agent via `get_owned_agent`, looks up any existing widget,
  and either updates `allowed_domains` and `config` or inserts a new row with a
  freshly minted `widget_key`. Returns the full `WidgetOut` payload. The
  frontend uses this for both initial provisioning and subsequent edits from
  `ConfigForm.vue`.
- **PATCH /agents/{id}/widget** — partial update for fields the upsert does
  not cover (`is_active`, plus selectively patched `allowed_domains` /
  `config`). Used by `Stats.vue`'s toggle button.
- **DELETE /agents/{id}/widget** — drops the widget row entirely. Hard delete:
  the `widget_key` immediately stops resolving and the script tag on any host
  page goes dark.
- **POST /agents/{id}/widget/regenerate-key**
  (`backend/app/api/v1/widgets.py:155`) — rotates the `widget_key` in place
  while preserving the config, allowlist, and counter. Use this when a key
  leaks: old scripts on the host site break immediately because the unique
  index is what the public router joins against.

The frontend wraps these in a single `EmbedCode.vue` component that surfaces
the script snippet and a one-click copy button.

## 4. Embed snippet

The script tag handed to the host site is fixed-shape:

```html
<script src="https://api.agentforge.com/api/v1/widget/embed.js"
        data-widget-key="WIDGET_KEY_HERE"></script>
```

`EmbedCode.vue` (`frontend/app/components/agent/widget/EmbedCode.vue:11`)
builds this string from `runtimeConfig.public.apiBase` and the live
`widget_key` so the user never has to assemble it by hand.

Two static assets serve the runtime:

- **GET /widget/embed.js** (`backend/app/api/v1/widgets.py:411`) — returns the
  loader from `backend/app/static/widget-embed.js`. The loader reads
  `data-widget-key` off its own `<script>` tag, calls
  `/widget/{key}/config` to fetch the visual config, paints the chat bubble in
  the configured corner using `primary_color`, and on click mounts an iframe
  pointing at the embed page.
- **GET /widget/embed/{widget_key}** (`backend/app/api/v1/widgets.py:416`) —
  returns the static HTML shell from `backend/app/static/widget-embed.html`.
  The shell loads the actual chat UI, which in turn calls the public chat and
  WebSocket endpoints with the key from its URL.

Both responses are read from disk on every request in development and cached
through `functools.lru_cache` in production, so editing the static files
in-place picks up automatically while iterating.

## 5. Public API for widget

Three public endpoints (no JWT, gated only by `widget_key`) live under
`/api/v1/widget` and are mounted via `public_router`
(`backend/app/api/v1/widgets.py:39`).

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/widget/{key}/config` | Returns `WidgetPublicConfig` — agent name plus the visual `config` blob. No secrets. Joins `agent_widgets` with `agents` and requires both `is_active`. |
| `POST` | `/widget/{key}/chat` | Submits a message and starts a `Run`. Returns the `run_id`. |
| `WS` | `/widget/{key}/ws/{run_id}` | Streams the run via Redis pub/sub on channel `run:{run_id}`. Authenticates the run by joining `Run` against `agent_widgets` where the widget owns the run's user. |

`WidgetPublicConfig` (`backend/app/schemas/widget.py:52`) is deliberately
narrow — it never exposes the `widget_key` itself, the allowlist, or any
owner-facing analytics. Everything the embed needs to render lives in
`agent_name` plus the `config` dict.

The WebSocket short-circuits if the run is already in a terminal status: it
sends a single `done` event with the cached `result` / `error_message` and
closes. Otherwise it subscribes to Redis and pipes JSON frames straight through
until either a `done` event or the per-run timeout (`TIMEOUT_SECONDS + 30`)
fires.

## 6. Domain allowlist

`allowed_domains` is a list of bare hostnames (no scheme, no path) validated
with `DomainStr` in `backend/app/schemas/widget.py:7`. The regex permits
alphanumerics, hyphens, and dot-separated labels — i.e. real DNS names — and
the schema caps the list at 20 entries.

Origin enforcement happens on every chat call
(`backend/app/api/v1/widgets.py:243`):

```python
origin = request.headers.get("origin", "")
if widget.allowed_domains:
    origin_host = urlparse(origin).hostname or ""
    if not any(origin_host == d or origin_host.endswith(f".{d}") for d in widget.allowed_domains):
        raise HTTPException(403, "DOMAIN_NOT_ALLOWED")
```

Suffix matching means listing `example.com` admits `app.example.com` and
`docs.example.com` automatically, which matches what users expect from a
"whole brand" allowlist.

**An empty list disables the check entirely**, allowing any origin. That is a
deliberate dev affordance (so a localhost iframe works without ceremony), but
production deployments should always populate the list — see §12.

## 7. Public widget chat = a special agent run

A widget chat is not a separate primitive: it is a normal `Run` row that the
public endpoint creates on behalf of the widget owner.

`POST /widget/{key}/chat` (`backend/app/api/v1/widgets.py:206`) does, in
order:

1. **Per-IP rate limit** — `rl:widget:{key}:{ip}` capped at 10 / minute.
2. **Resolve widget + agent + owner** in a single JOIN, requiring the widget,
   agent, and owner to all be active.
3. **Per-owner rate limit** — `rl:widget_owner:{user_id}` capped at 120 /
   minute, aggregated across every widget the owner runs. This is the
   "SEC-H13" cap that stops a botnet from spreading load across IPs to drain
   credits.
4. **Origin check** against `allowed_domains`.
5. **Model selection + BYOK + credit check** — picks a model via
   `select_model(user.tier, agent.model_preference, message)`. If the owner
   has a BYOK key for that provider, no credits are charged; otherwise the
   owner's `credits` must cover the call or the request 402s.
6. **Concurrency check** — a deterministic `pg_advisory_xact_lock` keyed by
   `crc32(user_id)` serializes the count, then compares active runs against
   `get_concurrent_limit(user.tier)`.
7. **Insert `Run`** (status `PENDING`, `user_id = widget.user_id`) and bump
   `total_conversations` + `last_conversation_at` in the same transaction.
8. **Dispatch** `run_agent_task.delay(run.id)` to the Celery worker.

The frontend then opens the WebSocket and consumes events exactly as it would
for an authenticated run.

## 8. Limitation: no context about the embedding page

The widget runtime **does not** send the host page's URL, title, scroll
position, or DOM content to the backend. The `WidgetChatRequest` payload is
just `{ "message": str }` (`backend/app/schemas/widget.py:22`), so the agent
has no idea which site it is embedded on or what the user is looking at.

That means "summarize this page" / "what does this article say" prompts will
not work out of the box. If you need page-aware behaviour today, the workaround
is to enable the `web_scrape` tool on the agent and have the user paste the
URL into chat — the tool then fetches the page server-side. Tightening this
gap is on the roadmap (§13).

## 9. Sequence

```mermaid
sequenceDiagram
    participant U as End user
    participant H as Host site
    participant W as Widget iframe
    participant API as AgentForge API
    participant Q as Celery worker
    participant R as Redis pub/sub

    U->>H: visits host site
    H->>API: GET /widget/embed.js
    API-->>H: loader JS
    H->>API: GET /widget/{key}/config
    API-->>H: agent_name + visual config
    U->>W: clicks bubble, types message
    W->>API: POST /widget/{key}/chat
    API->>API: rate-limit, allowlist, credits
    API->>API: INSERT Run, bump counter
    API-->>W: 201 { run_id }
    W->>API: WS /widget/{key}/ws/{run_id}
    API->>R: SUBSCRIBE run:{run_id}
    Q->>R: PUBLISH chunks
    R-->>API: chunks
    API-->>W: stream events
    Q->>R: PUBLISH done
    API-->>W: done, close
```

## 10. Stats

Two layers of telemetry track widget activity:

- The `agent_widgets` row carries `total_conversations` and
  `last_conversation_at`, both updated in the same transaction that inserts
  the run. `Stats.vue` reads these directly to show the conversation count
  and last-seen timestamp on the management screen.
- Because every widget chat is a real `Run` owned by the widget's user, the
  full `/analytics` stack — cost, latency, success rate, tool-call histograms
  — applies without any extra plumbing. Filter analytics queries by
  `agent_id` to scope to a single widget.

## 11. API endpoints

**Management (authenticated, JWT required)**

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/agents/{id}/widget` | Fetch widget config; returns `data: null` when not provisioned. |
| `POST` | `/agents/{id}/widget` | Create or replace widget config. |
| `PATCH` | `/agents/{id}/widget` | Patch `is_active`, `allowed_domains`, or `config`. |
| `DELETE` | `/agents/{id}/widget` | Remove the widget (key stops resolving immediately). |
| `POST` | `/agents/{id}/widget/regenerate-key` | Rotate `widget_key` in place. |

**Public (no auth, gated by `widget_key`)**

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/widget/embed.js` | Loader script for the `<script>` tag. |
| `GET` | `/widget/embed/{key}` | Embed HTML page (iframe target). |
| `GET` | `/widget/{key}/config` | Public visual config for the embed. |
| `POST` | `/widget/{key}/chat` | Submit a message, start a run. |
| `WS` | `/widget/{key}/ws/{run_id}` | Stream run events. |

## 12. Security

- **The `widget_key` is public by design.** It ships in the host site's HTML
  and is visible to anyone who views source. The threat model treats it as a
  per-widget identifier, not a secret — abuse is mitigated by the allowlist
  and rate limits, not by hiding the key.
- **Allowed-domain enforcement is server-side.** The origin check runs on
  every chat call before any LLM work happens. CSP / iframe sandboxing on the
  host site is a useful belt, but the suspenders live in the API.
- **Two rate-limit layers.** Per-IP (`10/min`) blocks naive abuse from a
  single client; per-owner (`120/min`) caps the aggregate credit-burn rate
  across every widget the owner controls so a botnet across many IPs can't
  spread load to escape the per-IP cap.
- **Chat cost is billed to the widget owner.** If a key escapes onto an
  unrelated site and `allowed_domains` is empty, the owner pays for every
  conversation until they either populate the allowlist, disable the widget,
  or regenerate the key. Always set the allowlist before going live.
- **Key rotation is instant.** `regenerate-key` mutates the same row and the
  unique index ensures any existing `<script>` tags carrying the old value
  resolve to nothing on the next request.
- **Owner liveness is checked on every call.** The chat endpoint joins on
  `User.is_active`; suspending an owner immediately disables every widget
  they own without per-widget bookkeeping.

## 13. Roadmap

- **Page context injection** — pass `page.url`, `page.title`, and a short
  excerpt of visible text into the agent prompt so "summarize this" works
  natively, with an opt-in toggle on `WidgetConfig`.
- **Per-conversation cost cap** — a `max_cost_per_conversation` config field
  enforced in `widget_chat` before run dispatch, so a single user can't drain
  the credit budget with one runaway prompt.
- **Embed analytics dashboard** — a dedicated view alongside `Stats.vue`
  showing referrer breakdown, conversation funnel, and message-volume time
  series scoped to the widget.
- **Signed origin tokens** — optional HMAC handshake so the host site can
  bind a conversation to an authenticated end-user identity it already has.
