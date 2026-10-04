# Tools

## 1. Purpose

**Tools** are the verbs an agent has access to. The LLM picks one, calls it
with arguments, the engine executes it, and the result is fed back as a
`tool_result` block until the model responds. Tools turn a chat model into
an agent — extending it with **web search**, **HTTP requests**, **file
creation**, **SQL queries**, **email/Slack notifications**, **image
generation**, and integrations with **arbitrary REST APIs** or **external
MCP servers**.

Every tool a run may call is declared on the agent (`agent.tools: list[str]`)
and resolved at run time by the registry. The base contract is intentionally
tiny — see `backend/app/tools/base.py:17`.

## 2. The three categories

AgentForge supports three kinds of tools, all loaded through one entry point
(`get_tools_async()` in `backend/app/tools/registry.py:307`):

| Category | Source | Lifecycle | Where it lives |
| --- | --- | --- | --- |
| **Built-in** | 17 fixed Python classes shipped with the backend. | Hardcoded `_FACTORIES` map, instantiated fresh per run. | `backend/app/tools/<name>.py` |
| **Custom HTTP tools** | User-defined: name + JSON Schema + URL template + auth. | Loaded per user, executed via `CustomToolExecutor`. | `backend/app/tools/custom_tool_executor.py:59` |
| **MCP server tools** | Discovered from external Model Context Protocol servers. | Listed by remote `tools/list`, proxied through `McpToolExecutor`. | `backend/app/tools/mcp_tool_executor.py:15`, `backend/app/tools/mcp_client.py:48` |

The agent's `tools` array can mix all three — built-in slugs like
`web_search`, custom tool names like `stripe_create_charge`, and MCP-prefixed
names like `mcp_<server>_<tool>` (`backend/app/tools/registry.py:215-238`).

## 3. Built-in tools — full catalogue

All built-in tools are registered in `_FACTORIES`
(`backend/app/tools/registry.py:27-45`). A fresh instance is created per run
to avoid shared state (e.g. `EmailSendTool` keeps a per-run send counter).

| Slug | One-line purpose | File |
| --- | --- | --- |
| `calculator` | Safe AST-evaluated math expression (`+ - * / // % **`, `abs`, `round`, `min`, `max`). | `backend/app/tools/calculator.py:76` |
| `code_execute` | Run a short Python or JavaScript snippet in a sandbox for calculations or data processing. | `backend/app/tools/code_execute.py:19` |
| `database_query` | Execute a read-only SQL query against a configured database (writes blocked). | `backend/app/tools/database_query.py:36` |
| `email_send` | Send a plain-text or HTML email to a single recipient. | `backend/app/tools/email_send.py:19` |
| `file_create` | Create a downloadable `.txt`, `.md`, or `.csv` attachment for the run. | `backend/app/tools/file_create.py:28` |
| `github` | Browse repos, manage issues/PRs, read files, and search code on GitHub. | `backend/app/tools/github_tool.py:30` |
| `google_sheets` | Read from or write to a Google Spreadsheet range. | `backend/app/tools/google_sheets.py:22` |
| `http_request` | Make an arbitrary `GET/POST/PUT/PATCH/DELETE` request to an API endpoint. | `backend/app/tools/http_request.py:21` |
| `deep_research` | Commission a Deep Research report mid-task: a child research run (credits × depth multiplier, plan's depths); returns the summary + sources, registered as [S#] in the caller's citations. Max 2 per task. See docs/features/deep-research.md §9. | `backend/app/tools/deep_research.py` |
| `image_generate` | Generate images (GPT Image / Gemini image models, provider fallback), stored as run attachments. See §3a. | `backend/app/tools/image_generate.py` |
| `json_transform` | Extract value by dot-path, filter arrays, list keys, or pretty-print JSON. | `backend/app/tools/json_transform.py:9` |
| `pdf_read` | Download a PDF by URL and extract its text content. | `backend/app/tools/pdf_read.py:16` |
| `regex_tool` | Run `findall`, `search`, `match`, or `sub` with a regex pattern against text. | `backend/app/tools/regex_tool.py:20` |
| `s3_upload` | PUT content to cloud storage via a caller-supplied presigned URL. | `backend/app/tools/s3_upload.py:35` |
| `slack_notify` | Post a message to a Slack channel via webhook. | `backend/app/tools/slack_notify.py:15` |
| `text_to_speech` | Convert text to speech audio. | `backend/app/tools/text_to_speech.py:27` |
| `web_scrape` | Fetch a web page and extract readable text (no JavaScript execution). | `backend/app/tools/web_scrape.py:18` |
| `web_search` | Search the web (DuckDuckGo) and return titles, URLs, and snippets. | `backend/app/tools/web_search.py:11` |

## 3a. Generated files and image generation

**Where tool output is stored.** Every file a tool produces — images
(`image_generate`), audio (`text_to_speech`), documents (`file_create`) — goes
through `save_generated_file()` (`backend/app/utils/storage.py`) into the
configured storage backend:

| Environment | Backend | Location |
|---|---|---|
| Dev (docker) | `STORAGE_BACKEND=local` | volume `uploads_data` → `/data/uploads/{user_id}/{run_id}/{id}_{name}` |
| Production | `STORAGE_BACKEND=s3` (Cloudflare R2) | bucket key `{user_id}/{run_id}/{id}_{name}` |

- Files are attachments of their run (`runs.attachments`, `source: "tool"`);
  a chat reply carries the files its run generated (`chat_messages.attachments`).
- Served by `GET /api/v1/files/{run_id}/{id}_{name}` — owner only; on S3 a
  307 to a presigned URL. The UI fetches with the bearer token and shows
  images through blob URLs (run page *Generated Files* grid with a viewer,
  inline images in chat).
- Lifetime = the run's: removed with the run (`delete_run_files`). The hourly
  `cleanup_orphan_uploads` only removes directories of runs / A/B tests that
  don't exist (failed requests).
- Not stored: provider URLs (they expire within an hour) or image bytes in the
  database or in the conversation (thousands of tokens for nothing).
- R2/S3 in production needs a CORS rule allowing `GET` from the app origin,
  because the browser follows the 307 to the presigned URL with `fetch`.

**Image generation** (`backend/app/core/image_gen.py`):

- Providers in `IMAGE_GEN_PROVIDERS` order (default `openai,google`); those
  without an API key are skipped. Quota / auth / outage falls through to the
  next provider; a safety refusal does not.
  - `openai`: `IMAGE_GEN_OPENAI_MODEL` (default `gpt-image-2`), WebP output.
    `gpt-image-2`+ take exact sizes per aspect ratio (e.g. 16:9 → 1536×864);
    older GPT Image models use the three standard sizes.
  - `google`: `IMAGE_GEN_GOOGLE_MODEL` (default `gemini-3.1-flash-image`),
    one generateContent call per image. **The Gemini free tier has no image
    quota** (429 `limit: 0`), so image generation needs a paid key.
- Tool input: `prompt`, `aspect_ratio` (1:1, 3:2, 2:3, 4:3, 3:4, 16:9, 9:16),
  `quality` (auto / low / medium / high — OpenAI; Gemini ignores it), `n` ≤ 4.
  Max `IMAGE_GEN_MAX_PER_RUN` (5) images per run. Timeout 180 s.
- Who pays (`backend/app/core/image_billing.py`, details in docs/PRICING.md):
  a user with their own OpenAI/Google key (BYOK) generates with **only** those
  keys — no credits, no cap, no fallback to platform keys. Otherwise credits
  per image (low 2 · standard 3 · high 6), a daily cap per plan (Free 0,
  Pro 30, Business 200, reset 00:00 UTC) and `high` only on Business (others
  get `medium`). The agent model is irrelevant — a Claude agent's images are
  made by OpenAI/Gemini through this tool.
- Cost: `IMAGE_GEN_*_COST_PER_IMAGE` (estimates — set from current pricing) is
  added to the run's `total_cost` and counts toward the agent budget; the
  tool call records provider, model, size, quality, tokens, cost, billing
  mode and credits (`tool_calls[].image_generation`); `run.credits_used`
  includes image credits.
- Metrics: `image_generations_total{provider,outcome}`,
  `image_generation_duration_seconds{provider}`.

## 4. Tool lifecycle in a run

Tools are resolved once per run, immediately after the engine picks a model.
The flow through `backend/app/core/engine.py:246-249`:

1. `tools = await get_tools_async(agent.tools or [], user_id=run.user_id)`
   returns one `Tool` instance per allowed name. Built-ins come from
   `_FACTORIES`, custom tools from the `custom_tools` table, and MCP tools
   (`mcp_*`) from `_load_mcp_tools` (`registry.py:244-304`).
2. `t.set_run_context(run.id, run.user_id)` (`base.py:26`) wires per-run
   identifiers onto each instance — used by `file_create` to scope writes
   and by `CustomToolExecutor` to look up secrets.
3. `tool_map = {t.name: t for t in tools}` indexes them by name.
4. When the LLM emits a `tool_use` block, the engine calls
   `await tool.execute(**tc.input)` (`engine.py:476`, `:483`). `execute()`
   wraps `_run()` with a 30-second timeout and 10 KB output truncation
   (see §5).
5. The `ToolResult` is converted to a provider-specific `tool_result` block
   via `adapter.format_tool_results()` and appended to the message list.

`get_active_tool_names()` (`registry.py:128`) is the read-only counterpart
the UI uses for the agent builder.

## 5. Tool result contract

The shared shape every tool returns:

```python
# backend/app/tools/base.py:10
@dataclass
class ToolResult:
    content: str               # text fed back to the LLM
    is_error: bool = False     # surfaces as an error tool_result block
    metadata: dict = field(default_factory=dict)  # e.g. {"attachment": {...}}
```

Tools may return a `ToolResult` directly, or a plain `str` which `execute()`
auto-wraps. Two hard limits apply in `Tool.execute()`
(`backend/app/tools/base.py:30-53`):

- **`TOOL_TIMEOUT_SECONDS = 30`** — `asyncio.wait_for` raises and the result
  becomes a non-fatal `is_error=True` payload.
- **`MAX_OUTPUT_BYTES = 10 * 1024`** — string results are encoded UTF-8 and
  truncated with an `[output truncated …]` suffix.

`execute()` **never raises** — any exception turns into a sanitized
`ToolResult(is_error=True)` so a misbehaving tool can't kill the run.

## 6. Custom HTTP tools

Pro/Business users can define HTTP-backed tools without writing Python. The
model is `CustomTool`, the executor is `CustomToolExecutor`, and the API
lives under `/api/v1/custom-tools` (`backend/app/api/v1/custom_tools.py`).

A custom tool consists of:

| Field | Purpose |
| --- | --- |
| `name`, `display_name`, `description` | Schema the LLM sees. `name` must not collide with built-ins — checked at `custom_tools.py:97`. |
| `input_schema` | JSON Schema defining what arguments the LLM may pass. |
| `http_method` | One of `GET / POST / PUT / PATCH / DELETE` (`custom_tool_executor.py:14`). |
| `url_template` | URL with `{{param}}` placeholders. Values are **URL-encoded** before insertion (`custom_tool_executor.py:38`). |
| `headers_template`, `body_template`, `query_params_template` | Recursively resolved by `_resolve_dict_placeholders` (`:41`). |
| `auth_type` + `auth_config` | `bearer / api_key / basic / none` — credentials are encrypted at rest (`encrypt_api_key`, `custom_tools.py:157`) and applied in `_apply_auth` (`custom_tool_executor.py:275`). |
| `timeout_seconds` | Capped at the global 30s tool ceiling (`custom_tool_executor.py:87`). |

**Placeholder resolution** in `_run` (`custom_tool_executor.py:176-181`)
merges LLM-supplied `kwargs` with decrypted secrets from `_resolve_secrets`
(see §8). Secrets win on key collision, so an LLM cannot shadow a real
secret by passing it as a tool argument.

Every request goes through `safe_async_client` + `check_ssrf`
(`backend/app/tools/_ssrf.py`); redirects are followed manually so each hop
is re-checked (`custom_tool_executor.py:226-271`).

`POST /custom-tools/{id}/test` (`custom_tools.py:247`) lets the owner dry-run
a tool with sample input — rate-limited to 10/min.

## 7. MCP server tools

The **Model Context Protocol** (MCP) is an open spec for connecting LLMs to
external tool servers. AgentForge speaks MCP over **SSE** and **Streamable
HTTP** transports via a lightweight client at `backend/app/tools/mcp_client.py`
(no dependency on the upstream `mcp` SDK).

### Adding a server

The user POSTs to `/api/v1/mcp-servers` with `{name, url, transport, auth_type,
auth_config, headers}` (`backend/app/api/v1/mcp_servers.py:127`). The URL is
SSRF-checked before persistence (`:175-181`); auth credentials are encrypted.
Tier limits (`MCP_SERVER_LIMITS`) and a 10/hour create rate limit apply.

### Tool discovery

`POST /mcp-servers/{id}/discover` (`mcp_servers.py:343`):

1. `McpClient.initialize()` opens an SSE stream (or POSTs `initialize` for
   streamable transports) and stores the session endpoint
   (`mcp_client.py:106-176`).
2. `McpClient.list_tools()` issues `tools/list` and returns the catalogue.
3. The endpoint diffs against `mcp_server_tools` — new tools inserted,
   existing tools refreshed, removed tools deleted (`mcp_servers.py:371-394`).
4. `last_discovered_at` is set; failures persist a `sanitize_error`-cleansed
   message to `last_error` (PRODUCTION_AUDIT SEC-H6).

### Proxying at run time

`_load_mcp_tools` (`registry.py:244`) builds one `McpToolExecutor` per
enabled row, decrypting server auth config with
`asyncio.to_thread(decrypt_api_key, …)` because PBKDF2 is CPU-bound
(`registry.py:285`). At call time the executor opens a one-shot `McpClient`,
runs `initialize()` + `call_tool()`, and returns the joined text content
(`mcp_tool_executor.py:58-69`). Errors are passed through `sanitize_error`
before reaching the LLM.

Individual MCP tools toggle on/off without re-discovery via
`PATCH /mcp-servers/{server_id}/tools/{tool_id}` (`mcp_servers.py:456`);
only `is_enabled=True` tools are loaded.

## 8. Secret resolution

Both custom tools and MCP servers may need credentials the LLM should never
see. AgentForge resolves `{{SECRET_NAME}}` placeholders against the user's
encrypted **secrets vault** (`Secret` model), scoped to:

- the executing user's own secrets, **plus**
- secrets owned by the user's **active organization**.

The implementation is `_resolve_secrets` (`custom_tool_executor.py:119-174`).
The visibility filter is the two-condition `or_` at `:158-160` — this
replaced an earlier filter that included `Secret.org_id IS NOT NULL`, which
let any user read **every** org's secrets (PRODUCTION_AUDIT **CRIT-SEC-1**).
Always go through this helper rather than building ad-hoc queries.

## 9. Schema overrides from the database

The hardcoded `description` / `input_schema` on each built-in `Tool` subclass
are **defaults**. Admins can override them in the `tools` table (model
`backend/app/models/tool.py`), and the registry merges those overrides at
load time:

```python
# backend/app/tools/registry.py:325-334
tool = _FACTORIES[name]()
meta = metadata[name]
if meta.get("description"):
    tool.description = meta["description"]
if meta.get("input_schema"):
    tool.input_schema = meta["input_schema"]
```

DB metadata is cached in-process for `_CACHE_TTL = 60` seconds
(`registry.py:51`). The cache is double-checked under an `asyncio.Lock` to
avoid stampedes. Cross-worker invalidation is handled by
`invalidate_tool_cache()` (`:64`), which publishes on the `tools` channel of
the Redis pubsub used by `app/core/cache_invalidation.py`. If a tool is
absent from the DB (i.e. soft-disabled by an admin), it is skipped at load
time with a `tool_skipped … reason=inactive_in_db` debug log (`:322`).

## 10. Security guards

Defence in depth across `base.py`, `_ssrf.py`, and per-tool helpers:

- **SSRF blocklist** on every outbound URL — `http_request.py:64`,
  `custom_tool_executor.py:188, :240`, `mcp_client.py:100, :130`. Redirects
  followed manually so each hop is re-validated.
- **Per-tool output cap** 10 KB (`base.py:41-43`) and **timeout** 30 s
  (`base.py:33`).
- **SQL write detection** — `_WRITE_KEYWORDS` in `database_query.py:19`
  rejects any matching token.
- **AST-only eval** in `calculator.py` — `_SafeEval` (`:32`) whitelists
  nodes; no `eval()`, no attribute access. Exponents capped at `10000` (`:53`).
- **ReDoS guard + replacement cap** in `regex_tool.py:7-10`
  (`_MAX_PATTERN_LEN`, `_MAX_TEXT_BYTES`, `_MAX_REPLACEMENT_LEN`,
  `_MAX_FINDALL_RESULTS`).
- **URL-encoded path segments** in `github` and `google_sheets` against
  path traversal via repo/owner/sheet IDs.
- **HTTPS-only** in `s3_upload.py:77-78` — non-`https` presigned URLs
  rejected.
- **CRLF header injection guard** in `custom_tool_executor.py:202-204`.
- **Blocked headers** — `host`, `x-forwarded-*`, `forwarded`,
  `cf-connecting-ip` cannot be set by templates or LLM input
  (`http_request.py:15-18`, `custom_tool_executor.py:20-23`).
- **5 MB response cap** enforced both by `Content-Length` and streamed
  chunk counting.
- **Sanitized errors** — MCP failures pass through `sanitize_error`
  (`mcp_tool_executor.py:69`, `mcp_servers.py:401`).

## 11. Sandbox mode

The `/agents/{id}/sandbox` endpoint (`backend/app/api/v1/runs.py:567`) runs
an agent inline without spending credits or persisting history — useful for
the playground. Side-effect tools are **blocked** in this mode:

```python
# backend/app/api/v1/runs.py:441
_SANDBOX_BLOCKED_TOOLS = frozenset({"email_send", "slack_notify", "s3_upload"})
```

At dispatch (`runs.py:510-519`) the agent's tool list is intersected with
`_BUILTIN_SET` and `_SANDBOX_BLOCKED_TOOLS` is subtracted. Custom tools and
MCP tools are also disabled in sandbox — the playground is intentionally
restricted to read-only built-ins.

## 12. API endpoints

| Method | Path | Purpose | File |
| --- | --- | --- | --- |
| `GET` | `/api/v1/tools` | List active tools (built-in + custom + MCP) for the agent-builder UI. | `backend/app/api/v1/tools.py:19` |
| `GET` | `/api/v1/custom-tools` | List caller's custom tools; `search` and `method` filters. | `custom_tools.py:48` |
| `POST` | `/api/v1/custom-tools` | Create — Pro/Business, tier-limited. | `custom_tools.py:83` |
| `GET` | `/api/v1/custom-tools/{id}` | Fetch one. | `custom_tools.py:182` |
| `PUT` | `/api/v1/custom-tools/{id}` | Update (owner only). | `custom_tools.py:192` |
| `DELETE` | `/api/v1/custom-tools/{id}` | Soft-delete (owner only). | `custom_tools.py:228` |
| `POST` | `/api/v1/custom-tools/{id}/test` | Dry-run, 10/min. | `custom_tools.py:247` |
| `GET` | `/api/v1/mcp-servers` | List servers (personal + org). | `mcp_servers.py:92` |
| `POST` | `/api/v1/mcp-servers` | Register — Pro/Business, 10/hour. | `mcp_servers.py:127` |
| `GET` | `/api/v1/mcp-servers/{id}` | Details with discovered tools. | `mcp_servers.py:223` |
| `PATCH` | `/api/v1/mcp-servers/{id}` | Update (owner only). | `mcp_servers.py:245` |
| `DELETE` | `/api/v1/mcp-servers/{id}` | Soft-delete (owner only). | `mcp_servers.py:323` |
| `POST` | `/api/v1/mcp-servers/{id}/discover` | Sync remote `tools/list`. | `mcp_servers.py:343` |
| `POST` | `/api/v1/mcp-servers/{id}/test` | Probe connectivity. | `mcp_servers.py:420` |
| `PATCH` | `/api/v1/mcp-servers/{server_id}/tools/{tool_id}` | Enable/disable a tool. | `mcp_servers.py:456` |

Routers are wired in `backend/app/api/v1/__init__.py:18, :41, :47`.

## 13. Adding a new built-in tool

The minimum recipe:

1. **Create the class** at `backend/app/tools/<slug>.py`:

   ```python
   from app.tools.base import Tool, ToolResult

   class MyTool(Tool):
       name = "my_tool"
       description = "One-line summary for the LLM."
       input_schema = {
           "type": "object",
           "properties": {"text": {"type": "string"}},
           "required": ["text"],
       }

       async def _run(self, text: str, **kwargs) -> str:
           return f"processed: {text}"
   ```

2. **Register** in `_FACTORIES` (`backend/app/tools/registry.py:27`) so the
   engine can instantiate it.

3. **Insert a row** into the `tools` table via an Alembic migration with
   the same `name`, a `display_name`, `category`, `sort_order`, and
   `is_active=true`. Without a DB row the registry will skip it as
   "inactive in DB" (`registry.py:321-323`).

4. If the tool causes side effects, add it to `_SANDBOX_BLOCKED_TOOLS`
   (`backend/app/api/v1/runs.py:441`).

5. If the tool needs the run id or user id (e.g. to write an attachment),
   read them from `self._run_id` / `self._user_id` — they are set by
   `set_run_context` before `_run` is called.

## 14. Resolution diagram

```mermaid
flowchart TD
    A[Engine starts run] --> B[get_tools_async&#40;agent.tools, user_id&#41;]
    B --> C{For each name}
    C -->|in _FACTORIES| D[Instantiate built-in class]
    C -->|starts with mcp_| E[Queue for _load_mcp_tools]
    C -->|otherwise| F[Queue for _load_custom_tools]

    D --> G[_load_tool_metadata]
    G -->|cache hit, &lt;60s| H[Use cached DB overrides]
    G -->|cache miss| I[SELECT from tools table]
    I --> H
    H --> J{Tool active in DB?}
    J -->|no| K[Skip — log tool_skipped]
    J -->|yes| L[Override description &amp; input_schema]

    E --> M[Decrypt server auth_config off-thread]
    M --> N[Build McpToolExecutor]
    F --> O[Build CustomToolExecutor]

    L --> P[Tool instance]
    N --> P
    O --> P
    P --> Q[set_run_context&#40;run_id, user_id&#41;]
    Q --> R[tool_map indexed by name]

    R --> S[LLM emits tool_use block]
    S --> T[tool.execute&#40;**input&#41;]
    T --> U[_run with 30s timeout &amp; 10KB cap]
    U --> V[ToolResult content/is_error/metadata]
    V --> W[adapter.format_tool_results]
    W --> X[Append to messages, next LLM step]
```
