# MCP / A2A — test cases

> Thuộc [agent-interop.md](agent-interop.md) · 2026-10-05 · Cột **KQ** ghi kết quả sau khi chạy.

**Môi trường:** stack docker dev (Postgres, Redis, Celery, backend), LLM thật `gemini-3.5-flash-lite`, user Pro tạm
(xoá sau khi chạy). **Client thật**, không giả lập:

| Client | Phiên bản | Đại diện cho |
|---|---|---|
| `@modelcontextprotocol/sdk` (TypeScript) | 1.32.0 | Claude Code, Cursor, VS Code… — MCP **legacy 2025-11-25** |
| `mcp` (Python) | 2.3.0 | client **modern 2026-07-28** (+ legacy, auto) |
| MCP Inspector CLI | 2.9.0 | công cụ kiểm tra chính thức |
| Claude Code | máy dev | client thật của người dùng |
| `a2a-sdk` (Python) | 1.2.1 | client A2A **1.0** và **0.3** (compat) |
| Caddy | 2 | reverse proxy production |

Bộ test đơn vị (`tests/test_interop.py`, 25 test) đã phủ từng quy tắc giao thức với run giả lập; các case dưới đây
chạy **đường thật**: auth → credit → Celery → engine → LLM → kết quả.

## A. Cài đặt & API key

| # | Case | Kỳ vọng |
|---|---|---|
| A1 | User Free bật MCP | 403 `PLAN`; tab Connect hiện "Upgrade to Pro" |
| A2 | Bật MCP + A2A, đặt tên tool / mô tả; tên sai; tên `get_run_result` | lưu đúng; 422; 422 |
| A3 | Agent có Approvals: bật → 409; bật approvals sau khi đã mở → gọi bị từ chối có giải thích | đúng |
| A4 | Key giới hạn theo agent: chỉ thấy agent đó; xoay key giữ giới hạn; agent không thuộc mình → 404 | đúng |
| A5 | Tab Connect: snippet Claude Code / Cursor / VS Code / curl, URL đúng, cảnh báo tool tác dụng phụ | hiển thị đúng, không lỗi console |

## B. MCP legacy — TypeScript SDK 1.32 (như Claude Code / Cursor)

| # | Case | Kỳ vọng |
|---|---|---|
| B1 | `connect` (initialize) + `listTools` | version 2025-11-25; tool của agent + `get_run_result`; schema đúng |
| B2 | `callTool` agent thật | câu trả lời của LLM; `structuredContent.status = completed`; credit bị trừ; run `origin = mcp`; hội thoại **không** hiện ở sidebar chat |
| B3 | Gọi tiếp với `conversation_id` | agent nhớ ngữ cảnh lượt trước |
| B4 | `onprogress` khi gọi | nhận ≥ 1 `notifications/progress` trước kết quả |
| B5 | Deep Research (`deep_research: quick`) | trả `status: running` + `run_id` trong ~45 s; `get_run_result` sau đó → báo cáo có nguồn |
| B6 | User hết credit | `isError: true` "Need N credits…" (không phải lỗi giao thức) |
| B7 | Không key / key sai / key chỉ `agents:read` gọi tool | SDK báo 401 / 401 / 403 `insufficient_scope` |
| B8 | Endpoint một agent `/mcp/agents/{id}` | chỉ agent đó |

## C. MCP modern — Python SDK 2.3

| # | Case | Kỳ vọng |
|---|---|---|
| C1 | mode `modern`: `server/discover`, `list_tools`, `call_tool` agent thật | `supportedVersions` có 2026-07-28; kết quả completed |
| C2 | mode `auto` | chọn modern; mode `legacy` cũng chạy |
| C3 | Gửi thô: header `Mcp-Name` sai, thiếu `_meta`, version lạ, `ping` | 400 `-32020` / 400 `-32602` / 400 `-32022` / 404 `-32601` |

## D. Client thật khác

| # | Case | Kỳ vọng |
|---|---|---|
| D1 | MCP Inspector CLI: `tools/list`, `tools/call` | liệt kê + gọi được |
| D2 | Claude Code: `claude mcp add --transport http … --header` → `claude mcp list` | "✓ Connected" |

## E. A2A — a2a-sdk 1.2.1

| # | Case | Kỳ vọng |
|---|---|---|
| E1 | Resolve card (SDK) | đọc được card; chọn interface 1.0 |
| E2 | Client 1.0 gửi tin (agent thật) | task COMPLETED, artifact có câu trả lời; run `origin = a2a` |
| E3 | Streaming 1.0 | nhận task → status updates → artifact → COMPLETED |
| E4 | Client **0.3** (compat) gửi tin | chạy được, định dạng 0.3 |
| E5 | Tiếp hội thoại bằng `contextId` | agent nhớ ngữ cảnh |
| E6 | `GetTask`, `ListTasks`, `CancelTask` | trạng thái đúng; cancel → `-32002` |

## F. Hạ tầng & bảo mật

| # | Case | Kỳ vọng |
|---|---|---|
| F1 | SSE qua **Caddy** (cấu hình production) | sự kiện tới từng cái, không bị gom tới cuối |
| F2 | `Origin` lạ | 403 |
| F3 | `get_run_result` với run của user khác | không lộ dữ liệu |
| F4 | > 10 lượt / phút / user | `isError` "Too many calls…" |
| F5 | Toàn bộ suite backend + typecheck / lint frontend | pass |

## Kết quả (2026-10-05)

**30/30 case đạt** sau khi sửa 6 lỗi tìm được trong lúc test (bảng dưới). Mọi agent call là LLM thật
(`gemini-3.5-flash-lite`); dữ liệu tạm đã xoá.

| # | KQ | Ghi chú |
|---|---|---|
| A1 | ✅ | API 403 `PLAN`; UI không có tab Connect, link `#connect` về tab Run |
| A2 | ✅ | bật A2A + đổi tên tool qua UI, snippet đổi theo tên; tên sai / `get_run_result` → 422 (unit) |
| A3 | ✅ | 409 `APPROVALS_ENABLED`; bật approvals sau đó → gọi bị từ chối có giải thích |
| A4 | ✅ | key "chỉ Acme Support" tạo qua UI → `agent_ids` đúng, 15 scope; xoay key giữ giới hạn; agent của người khác → 404 |
| A5 | ✅ | snippet Claude Code / Cursor / VS Code / curl đúng URL; không lỗi console |
| B1 | ✅ | TS SDK thương lượng **2025-11-25**; 3 tool theo thứ tự tên |
| B2 | ✅ | "Gói Pro có dung lượng 2 TB và giá 10 USD/tháng." (3,6 s), 1 credit, `origin = mcp` |
| B3 | ✅ | "gói kia, gói lớn hơn ấy?" → trả lời đúng gói Business (nhớ ngữ cảnh) |
| B4 | ✅ | nhận `notifications/progress` ("Thinking…") trước kết quả |
| B5 | ✅ | research quick xong trong 29 s (đường nhanh); ép chờ 5 s → `running` + `run_id` → 7 lần `get_run_result` → báo cáo 4 nguồn (38 s) |
| B6 | ✅ | `isError`: "Need 1 credits for this run…" |
| B7 | ✅ | 401 / 401 / 403 kèm thông báo rõ ("needs the 'runs:create' scope") |
| B8 | ✅ | endpoint một agent và key giới hạn: chỉ `acme_support` + `get_run_result` |
| C1 | ✅ | Python SDK mode **2026-07-28**: discover → list → call ("support@acme.example") |
| C2 | ✅ | auto → 2026-07-28; legacy → 2025-11-25 |
| C3 | ✅ | (400, -32020) (400, -32602) (400, -32022) (404, -32601) |
| D1 | ✅ | Inspector CLI list + call; **0 cảnh báo schema** (sau khi sửa lỗi #1) |
| D2 | ✅ | Claude Code: "✔ Connected"; `claude -p` tự gọi tool → "Gói Business… 10 TB… 25 USD/tháng" |
| E1 | ✅ | card: interface JSONRPC 1.0 + 0.3 |
| E2 | ✅ | client 1.0 non-streaming → COMPLETED, artifact "2 TB…" (3,1 s), `origin = a2a` |
| E3 | ✅ | streaming: task → statusUpdate → artifactUpdate → statusUpdate(COMPLETED) |
| E4 | ✅ | `CompatJsonRpcTransport` (0.3) → COMPLETED |
| E5 | ✅ | `contextId` → "Gói lớn hơn (Business) có giá 25 USD/tháng" |
| E6 | ✅ | GetTask COMPLETED; ListTasks theo context = 2; CancelTask → `TaskNotCancelableError` |
| F1 | ✅ | qua Caddy (cấu hình mới): progress ở 2,0 s, kết quả ở 5,46 s, không nén. Cấu hình cũ: stream **bị nén zstd** → client không đọc được sự kiện |
| F2 | ✅ | Origin lạ → 403; `http://localhost:3000` → 200 |
| F3 | ✅ | run của user khác → "Unknown run_id." |
| F4 | ✅ | lượt thứ 11+ trong phút → "Too many calls…" |
| F5 | ✅ | backend 500 pass (26 test interop); typecheck + lint sạch; credit: 400 − 22 = 378 khớp 14 run |

### Lỗi tìm được và đã sửa

| # | Lỗi | Phát hiện qua | Sửa |
|---|---|---|---|
| 1 | `outputSchema` dùng `type: ["string","null"]` — client chuyển sang dạng một kiểu (Gemini function declarations) có thể từ chối tool | Inspector `--strict` | một kiểu / thuộc tính; trường trống bị **bỏ khỏi** `structuredContent` thay vì `null` |
| 2 | **(có từ trước)** Tạo API key với cài đặt mặc định luôn lỗi 422: hộp thoại chọn sẵn 15 scope, schema chỉ cho 10 | UI test | tối đa = số scope hợp lệ; test hồi quy |
| 3 | Trang Developer bỏ `agent_ids` khi tạo key → giới hạn theo agent bị mất | UI test (DB `agent_ids = null`) | gửi `agent_ids`; thẻ key hiện "N agents only" |
| 4 | Thứ tự tool phụ thuộc id ngẫu nhiên khi agent tạo cùng lúc | unit test | sắp theo tên (vẫn xác định, dễ đoán) |
| 5 | So sánh `last_used_at` không múi giờ (SQLite) | unit test | chuẩn hoá như `expires_at` |
| 6 | Caddy nén SSE (zstd) | F1 so sánh cấu hình cũ / mới | `encode` chỉ áp cho loại nội dung thường |

### Chưa làm / lưu ý
- Uvicorn chờ các stream SSE đang mở khi reload / tắt (thấy trên dev) — khi deploy, stream A2A có thể kéo dài nhiều
  phút: đặt thời gian graceful shutdown phù hợp hoặc chấp nhận client kết nối lại (`GetTask`).
- `CancelTask` trả `-32002` (chưa huỷ được run); MCP Tasks và OAuth 2.1 (GĐ3) chưa làm — theo plan.
