# Agent thành MCP Server / A2A — phân tích & thiết kế

> Trạng thái: **GĐ1 (MCP) + GĐ2 (A2A) ✅ đã triển khai** — 30/30 case ([test cases](agent-interop-test-cases.md)); GĐ3 OAuth chưa làm · Cập nhật: 2026-10-05 · Thuộc
> [NEXT_GEN_FEATURES](../NEXT_GEN_FEATURES.md) #4

## 0. Bản 2 khác bản 1 ở đâu (và vì sao)

Bản 1 dựa một phần vào bản tóm tắt bằng model nhỏ. Bản 2 đọc **trực tiếp** spec gốc (markdown của
modelcontextprotocol.io, `specification.md` + `a2a.proto` của A2A) và **mã nguồn SDK chính thức** (TypeScript
`@modelcontextprotocol/sdk` 1.32.0, Python `mcp` 2.3.0, Python `a2a-sdk` 1.2.1). Những điểm bản 1 sai / thiếu:

| # | Bản 1 | Thực tế (nguồn) | Hệ quả thiết kế |
|---|---|---|---|
| 1 | Hỗ trợ `ping` | **`ping` đã bị bỏ** ở 2026-07-28 (changelog #5), nhưng **vẫn bắt buộc** ở legacy | `ping` chỉ cho request legacy |
| 2 | — | **Mọi result phải có `resultType`** (`"complete"`); `tools/list` + `server/discover` **bắt buộc `ttlMs` + `cacheScope`**; `serverInfo` nằm trong `result._meta` | định dạng result khác nhau theo thế hệ |
| 3 | Tasks là lớp 1 cho việc dài | **Không client nào** trong bảng hỗ trợ chính thức có Tasks (chỉ có MCP Apps / auth / skills) | Tasks **dời sang GĐ sau**; lớp chính = chờ có giới hạn + `get_run_result` |
| 4 | Chờ đồng bộ 90 s | TS SDK: `DEFAULT_REQUEST_TIMEOUT_MSEC = 60000`, `resetTimeoutOnProgress` **mặc định false** → 90 s bị client cắt | chờ tối đa **45 s** |
| 5 | Lỗi nghiệp vụ = lỗi JSON-RPC | Spec: lỗi nghiệp vụ trả trong result **`isError: true`** (model tự sửa được); mã `-32020…-32099` **chỉ spec được dùng** | hết credit, vượt gói… → `isError`, không tự đặt mã |
| 6 | TS SDK đã nói 2026-07-28 | TS SDK 1.32.0 (bản ổn định mới nhất): `LATEST_PROTOCOL_VERSION = "2025-11-25"` | **đa số client hôm nay là legacy** → legacy là đường chính, modern là đường song song |
| 7 | A2A method `a2a.SendMessage` (từ tóm tắt) | `SendMessage`, `GetTask`… (spec §5.3, `a2a.proto`); 0.3: `message/send`, `tasks/get`… | sửa tên |
| 8 | Endpoint `/mcp`, `/a2a` | Caddy chỉ chuyển `/api/*` về backend; `encode gzip` có thể **gom SSE** | đặt dưới `/api`; loại `text/event-stream` khỏi `encode`; kiểm qua Caddy thật |
| 9 | Agent Card ở `/.well-known/agent-card.json` theo domain | `a2a-sdk` tìm card ở **`{base_url}/.well-known/agent-card.json`** và chọn interface theo `protocolVersion` | mỗi agent một base URL; card khai **2 interface** (1.0 và 0.3) |

## 1. Mục tiêu

Agent trong AgentForge được **gọi từ bên ngoài theo chuẩn mở**:

- **MCP** — Claude Code, Cursor, VS Code, Gemini CLI… (GĐ1, API key) và claude.ai / Claude Desktop / ChatGPT
  connectors (GĐ3, OAuth) gắn agent như một *tool*.
- **A2A** — agent của hệ thống khác (ADK, LangGraph, CrewAI, …) giao việc cho agent của bạn như một *task*.

Mọi lần gọi đi qua **đúng đường của run hiện tại**: credit, giới hạn gói, BYOK, giới hạn chạy đồng thời, trích dẫn, KB.

## 2. MCP — những gì spec yêu cầu (đã kiểm chứng)

### 2.1 Hai thế hệ, một endpoint

| | **Legacy** (2025-03-26, 2025-06-18, **2025-11-25**) | **Modern** (2026-07-28) |
|---|---|---|
| Ai dùng hôm nay | TS SDK 1.32 → Claude Code, Cursor, VS Code, Inspector… | Python `mcp` 2.3 (auto: thử `server/discover` rồi lùi về legacy) |
| Mở đầu | `initialize` → server trả `protocolVersion` (của client nếu hỗ trợ, không thì bản mới nhất của server), `capabilities`, `serverInfo`, `instructions`; rồi `notifications/initialized` → **202** | **không handshake**; mỗi request mang `_meta`: `io.modelcontextprotocol/protocolVersion` (bắt buộc), `…/clientCapabilities` (bắt buộc), `…/clientInfo` (nên có) |
| Session | `Mcp-Session-Id` **tuỳ chọn** → **không cấp** (server của ta không giữ trạng thái) | không có; nếu client gửi thì bỏ qua |
| Header | `MCP-Protocol-Version` (từ 2025-06-18) | `MCP-Protocol-Version` + **`Mcp-Method`** + **`Mcp-Name`** (tools/call), phải khớp body (giá trị có thể là `=?base64?…?=`) |
| Method ta phục vụ | `initialize`, `notifications/initialized`, `ping`, `tools/list`, `tools/call` | **`server/discover`** (bắt buộc), `tools/list`, `tools/call` |
| Result | như cũ (không `resultType`) | **`resultType: "complete"`**; `tools/list` & `server/discover` thêm `ttlMs`, `cacheScope`; `_meta.io.modelcontextprotocol/serverInfo` |
| GET / DELETE | GET không mở stream → **405** (được phép) | **405** |

**Chọn thế hệ cho từng request:** có `params._meta["io.modelcontextprotocol/protocolVersion"]` hoặc header
`MCP-Protocol-Version: 2026-07-28` → modern; ngược lại → legacy (thiếu header → coi là 2025-03-26, spec cho phép).

### 2.2 Lỗi chuẩn (chỉ dùng mã spec định nghĩa)

| Tình huống | HTTP | JSON-RPC |
|---|---|---|
| Modern thiếu `_meta` bắt buộc | 400 | `-32602` Invalid params |
| Header ≠ body / thiếu `Mcp-Method`, `Mcp-Name` | 400 | `-32020` HeaderMismatch |
| Version không hỗ trợ | 400 | `-32022` UnsupportedProtocolVersion, `data.supported` |
| Method không có | 404 | `-32601` |
| Tool không tồn tại / tham số sai | 200 | `-32602` |
| `Origin` có mà không hợp lệ | 403 | (tuỳ chọn) lỗi không `id` |
| Không có / sai API key | 401 | `WWW-Authenticate: Bearer` |
| Thiếu scope | 403 | `WWW-Authenticate: Bearer error="insufficient_scope", scope="runs:create"` |
| **Lỗi nghiệp vụ** (hết credit, gói không cho research, vượt giới hạn đồng thời, run thất bại) | 200 | **result `isError: true`** + câu giải thích — model của client đọc và xử lý được |

### 2.3 Tool, kết quả, việc chạy lâu

- Tên tool: 1–128 ký tự `[A-Za-z0-9_.-]`, phân biệt hoa thường, **duy nhất**, **thứ tự cố định** (cache phía client).
  Mỗi agent một tool + tool chung **`get_run_result`**.
- `inputSchema`: `task` (bắt buộc, ≤ 10.000 ký tự), `conversation_id` (tuỳ chọn), `deep_research`
  (`quick|standard|deep`, chỉ liệt kê mức gói cho phép). `additionalProperties: false`.
- Kết quả: `content` = **câu trả lời dạng markdown** (kèm danh sách nguồn và `run_id`) + `structuredContent`
  `{run_id, status, answer, sources[], files[], credits_used, conversation_id, run_url}` theo `outputSchema`.
  *Lệch có chủ ý so với một SHOULD:* spec gợi ý chép JSON của `structuredContent` vào text block "để tương thích";
  ta để text là câu trả lời đọc được (model đọc tốt hơn, không tốn gấp đôi token) — `structuredContent` vẫn đầy đủ.
- Gọi agent mà client chỉ chờ **≤ 60 s**: server **chờ tối đa 45 s** (`MCP_SYNC_WAIT_SECONDS`), trong lúc chờ gửi
  `notifications/progress` qua SSE nếu client có `progressToken` (progress tăng dần theo bước; `message` = "Đang tìm
  kiếm web…", "Đang viết…"). Xong trong 45 s → kết quả. Quá 45 s → result `{status: "running", run_id}` kèm câu
  hướng dẫn *"gọi get_run_result với run_id này"* — model của client tự quay lại. Run **không bị huỷ** khi client
  đóng stream (spec: đóng stream = huỷ request; *request* MCP kết thúc, còn *run* là tài nguyên của AgentForge, vẫn
  xem được trên web và qua `get_run_result`).
- Hội thoại: `conversation_id` = chat session (spec: trạng thái qua nhiều request phải là **handle tường minh trong
  tham số**). Gọi lần đầu không có id → result trả id mới để gọi tiếp.

## 3. A2A — những gì spec yêu cầu (đã kiểm chứng)

- **Phiên bản:** header `A2A-Version` (`Major.Minor`); **trống = 0.3** (bắt buộc hiểu như vậy). Không hỗ trợ →
  `-32009 VersionNotSupportedError`. Một agent được phép có nhiều interface theo version.
- **Agent Card** (camelCase): `name, description, supportedInterfaces[{url, protocolBinding: "JSONRPC",
  protocolVersion}], version, capabilities{streaming: true, pushNotifications: false}, securitySchemes,
  securityRequirements, defaultInputModes, defaultOutputModes, skills[{id, name, description, tags, examples}]`.
  Đặt tại `{base}/.well-known/agent-card.json` với `base = …/api/a2a/agents/{id}` (cách `a2a-sdk` tìm card).
- **Method v1.0:** `SendMessage`, `SendStreamingMessage`, `GetTask`, `ListTasks`, `CancelTask`, `SubscribeToTask`.
  **0.3:** `message/send`, `message/stream`, `tasks/get`, `tasks/cancel`, `tasks/resubscribe`.
- **Dữ liệu v1.0:** Part `{"text"}` / `{"raw"|"url", filename, mediaType}` / `{"data", mediaType}`; enum dạng chuỗi
  `TASK_STATE_*`, `ROLE_USER|ROLE_AGENT`; stream `{"task"} | {"message"} | {"statusUpdate"} | {"artifactUpdate"}`.
  **0.3:** có `kind` (`text|file|data`, `status-update|artifact-update`), state `submitted|working|input-required|
  completed|canceled|failed|rejected|auth-required`, role `user|agent`.
- **Kết quả đi trong Artifact**, không trong Message (spec §3.7).
- **SendMessage mặc định là *blocking*:** phải chờ tới trạng thái kết thúc / bị gián đoạn, trừ khi
  `configuration.returnImmediately: true`. Streaming luôn trả cập nhật thời gian thực, đóng khi task kết thúc.
- **Lỗi:** `-32001` TaskNotFound, `-32002` TaskNotCancelable, `-32004` UnsupportedOperation, `-32005`
  ContentTypeNotSupported, `-32009` VersionNotSupported (+ lỗi JSON-RPC chuẩn).

## 4. Hiện trạng tận dụng được

| Có sẵn | Dùng cho |
|---|---|
| `_preflight_and_create_run` (model theo gói, credit, BYOK, giới hạn đồng thời, research theo gói) | mọi lần gọi từ ngoài đi cùng một đường |
| Platform API key (hash, scope, hết hạn, đếm request) | xác thực GĐ1–2 |
| Kênh Redis `run:{id}` (`text_delta`, `tool_call`, `research_progress`, `done`) | progress MCP, `statusUpdate` A2A |
| Chat session + lịch sử | `conversation_id` (MCP) / `contextId` (A2A) |
| Sources `[S#]`, file do agent tạo | `structuredContent` / Artifact |

**Thiếu (phải làm):** `PUBLIC_API_URL` (URL công khai để ghi vào card / snippet); huỷ một run; giới hạn key theo
agent; `runs.origin`; route Caddy / loại SSE khỏi `encode`.

## 5. Quyết định thiết kế

1. **Agent phải được bật riêng** (mặc định tắt) + **mô tả tool** do chủ agent viết (gợi ý sẵn từ mô tả agent).
2. **Endpoint:** `POST /api/mcp` (gateway — mọi agent đã bật mà key được phép) và `POST /api/mcp/agents/{id}` (một
   agent). A2A: `/api/a2a/agents/{id}` (+ `/.well-known/agent-card.json`).
3. **Legacy là đường chính, modern song song** (dual-era trên cùng endpoint) — theo bằng chứng mục 0.6.
4. **Chờ có giới hạn + `get_run_result`** là cơ chế cho việc dài; **Tasks (MCP) để GĐ sau** khi có client hỗ trợ.
5. **Xác thực GĐ1–2:** `Authorization: Bearer <platform key>` hoặc `X-API-Key`; **không** nhận JWT phiên web.
   Scope: `agents:read` (liệt kê) + `runs:create` (gọi). Key có thể **giới hạn theo agent**.
6. **Lỗi nghiệp vụ là `isError`** (MCP) / Task `FAILED` có `status.message` (A2A); mã lỗi giao thức chỉ dùng mã spec.
7. **Agent có Approvals: chưa cho bật** (client ngoài không duyệt được) — GĐ sau ánh xạ sang `input_required`.
8. **A2A:** phục vụ **1.0 và 0.3** (trống = 0.3 là bắt buộc; nhiều client cũ không gửi header). Blocking: chờ tới khi
   run kết thúc (đúng spec); card khuyến nghị streaming / `returnImmediately` cho Deep Research. Push notification: chưa.
   Input: text + data; file → `-32005 ContentTypeNotSupported`.
9. **Bảo mật:** `Origin` (có mà không thuộc `ALLOWED_ORIGINS` → 403); body ≤ 1 MB; rate limit run hiện có theo user +
   theo key; cảnh báo khi bật cho agent có tool tác dụng phụ; nội dung ngoài đi qua mọi lớp như API.
10. **Tự viết server, kiểm thử bằng client thật:** bề mặt nhỏ, cần kiểm soát auth / billing / dual-era. E2E bằng:
    **TS SDK 1.32** (legacy 2025-11-25 — đúng thứ client thật dùng), **Python `mcp` 2.3** (mode modern + legacy + auto),
    **MCP Inspector CLI 2.9**, **Claude Code thật** (`claude mcp add --transport http … --header`), **`a2a-sdk` 1.2.1**
    (client 1.0 và client 0.3).

## 6. Dữ liệu & cấu hình

- `agents.interop` JSONB: `{mcp: bool, a2a: bool, tool_name, tool_description}`.
- `platform_api_keys.agent_ids` JSONB (null = mọi agent đã bật).
- `runs.origin` (`mcp` | `a2a` | null) — thống kê, nhãn trên trang run.
- `PUBLIC_API_URL`, `MCP_SYNC_WAIT_SECONDS = 45`, `INTEROP_MAX_BODY_BYTES = 1 MB`.

## 7. Kế hoạch triển khai

| GĐ | Nội dung | Kiểm chứng |
|---|---|---|
| **1 — MCP** | dual-era: legacy (`initialize`, `notifications/initialized`, `ping`, `tools/list`, `tools/call`) + modern (`server/discover`, `tools/list`, `tools/call`, header validation, `_meta`); lỗi chuẩn; SSE + progress; chờ 45 s + `get_run_result`; `conversation_id`; `agents.interop`, `runs.origin`, key theo agent; huỷ run; Caddy (route + SSE không nén); tab **Connect** (bật/tắt, tên + mô tả tool, snippet Claude Code / Cursor / VS Code / curl, số lượt gọi) | unit test từng dòng bảng 2.1–2.2; E2E: TS SDK, Python SDK (modern/legacy/auto), Inspector CLI, **Claude Code thật** gọi agent + Deep Research qua `get_run_result`; credit đúng; qua Caddy SSE không bị gom |
| **2 — A2A** | Agent Card 2 interface; 1.0 + 0.3; SendMessage (blocking / `returnImmediately`), SendStreamingMessage, GetTask, ListTasks, CancelTask, SubscribeToTask; contextId → hội thoại; Artifact | `a2a-sdk` client 1.0 và 0.3: card, gửi, stream, get, cancel, hội thoại 2 lượt |
| **3 — OAuth 2.1** | Protected Resource Metadata (RFC 9728) ở gốc domain, AS metadata (RFC 8414), **Client ID Metadata Documents** (DCR chỉ để tương thích — đã deprecated), PKCE, màn hình đồng ý chọn agent, token gắn `resource` (RFC 8707), `iss` (RFC 9207), refresh, thu hồi | connector **claude.ai** / ChatGPT thật |
| 4 — sau | MCP Tasks (khi client hỗ trợ); Approvals → `input_required`; A2A push notification qua webhook; file input; MCP Apps (hiện báo cáo Deep Research tương tác trong Claude / ChatGPT / Cursor — đã được hỗ trợ rộng); `subscriptions/listen` + `listChanged` | — |

**Rủi ro & cách giảm:** MCP vừa đổi thế hệ (dual-era, test cả hai bằng SDK thật); timeout client (45 s + handle);
proxy gom SSE (cấu hình + kiểm thử qua Caddy); mô tả tool kém → agent không được gọi (gợi ý mô tả, xem trước như client
thấy); tool tác dụng phụ bị kích hoạt từ ngoài (opt-in, cảnh báo, key theo agent); A2A blocking lâu (khuyến nghị
streaming; Caddy `read_timeout` 600 s đủ cho run thường, Deep Research nên dùng stream / `returnImmediately`).

## Nguồn (đọc trực tiếp)

- MCP 2026-07-28: [changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog) ·
  [base protocol](https://modelcontextprotocol.io/specification/2026-07-28/basic) ·
  [Streamable HTTP](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http) ·
  [versioning](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning) ·
  [server/discover](https://modelcontextprotocol.io/specification/2026-07-28/server/discover) ·
  [tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) ·
  [progress](https://modelcontextprotocol.io/specification/2026-07-28/basic/patterns/progress) ·
  [authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) ·
  [Tasks](https://modelcontextprotocol.io/extensions/tasks/overview) ·
  [extension client matrix](https://modelcontextprotocol.io/extensions/client-matrix) ·
  [2025-11-25 lifecycle](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle)
- SDK: `@modelcontextprotocol/sdk` 1.32.0 (npm), `mcp` / `mcp-types` 2.3.0 (PyPI), `a2a-sdk` 1.2.1 (PyPI)
- A2A: [specification.md](https://github.com/a2aproject/A2A/blob/main/docs/specification.md) ·
  [a2a.proto](https://github.com/a2aproject/A2A/blob/main/specification/a2a.proto)

## MCP Apps — artifacts in the client's conversation (2026-10-05)

Implements the **MCP Apps** extension (SEP-1865, `io.modelcontextprotocol/ui`, UI protocol `2026-01-26`) so that
charts, tables, diagrams, documents and HTML pages from [Artifacts](artifacts.md) show up directly in Claude,
ChatGPT, VS Code…

| Part | How |
|---|---|
| UI resource | `ui://agentforge/artifacts`, `text/html;profile=mcp-app` — a self-contained page (`app/interop/mcp_app.html`); `resources/list` / `resources/read`; the `resources` capability |
| Tool → UI | `_meta.ui.resourceUri` (+ the older `ui/resourceUri` key) only on tools of agents that have `create_artifact` / `update_artifact` (and on `get_run_result`) — text-only agents don't get an empty frame |
| Result | `content` (text): the answer + an artifact summary with data checks — what the model reads and the fallback for hosts without MCP Apps · `structuredContent.artifacts`: summary (id, type, title, version, data_check) · `_meta["io.agentforge/artifacts"]`: full content, **for the view only** (chart data / HTML don't go into the model's context) |
| View | JSON-RPC over `postMessage`: `ui/initialize` → `ui/notifications/initialized`; receives `tool-input` / `tool-result` / `host-context-changed` (theme, host CSS variables, locale); sends `size-changed`, `ui/open-link` (to the run page). Charts drawn as SVG (value axis from 0, ticks covering the largest value), tables, documents (Markdown → HTML on the server: raw HTML escaped, no images, links validated), Mermaid diagrams, HTML pages (only on *Run preview*, nested `sandbox="allow-scripts"` with a no-network CSP, navigation guard) |
| Security | The view only accepts messages from `window.parent`; strings go in via `textContent`; the only external resource is the self-hosted Mermaid bundle, declared in `_meta.ui.csp.resourceDomains` (FRONTEND_URL) — hosts block everything else |

**Testing (real):** the official MCP SDK client (`@modelcontextprotocol/sdk`) calls the server (discovery + one real agent run
making 4 artifacts); a test host built on the official **`AppBridge`** (`@modelcontextprotocol/ext-apps` 2.0.3) on a
different origin, with the view served under the CSP that hosts build from `_meta.ui.csp` → the handshake works;
4 cards, data-check badges, Mermaid loads under the host CSP, the nested HTML computes correctly, `open-link`,
light / dark theme, text-only answer (the frame collapses), failed run; 0 console errors. Bugs found: the frame height
only grew (measured `documentElement.scrollHeight`); the top tick sat below the largest value (bar overflowed);
units repeated in table headers (also fixed in the app).

**Not done yet:** artifacts over A2A (could be `DataPart`); the app calling tools back (`tools/call` from the
view); fullscreen / pip display modes.
