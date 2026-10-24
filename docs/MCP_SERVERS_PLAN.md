# MCP Servers — kế hoạch cải tiến (chức năng + UI/UX)

> Created: 2026-10-21 · Trạng thái: **đang triển khai** — Q1–Q9 theo đề xuất (bạn yêu cầu triển khai từ đầu đến cuối ngày 2026-10-22; Q1 đã qua spike); tiến độ ở §16.
>
> Phạm vi: **MCP Servers trong Library** — agent của Heedpilot gọi tool trên server MCP bên ngoài (Heedpilot là *client*). Phần Heedpilot làm *server* MCP (tab Connect, `docs/features/agent-interop.md`, `mcp-oauth.md`) chỉ được nhắc khi liên quan.
>
> Ký hiệu bằng chứng:
> - **[code]** đọc trong code;
> - **[dữ liệu]** DB dev;
> - **[thử]** chạy thật: server tham chiếu bằng SDK MCP chính thức (`mcp` 2.3.0) trên máy, cùng agent `gemini-3.5-flash-lite` của tài khoản demo;
> - **[UI]** trình duyệt, 1440 và 390px, axe;
> - **[spec]** spec MCP 2026-07-28;
> - **[nguồn]** tài liệu bên ngoài (§15).

## Mục lục

0. Tóm tắt
1. MCP Servers để làm gì — người dùng và việc họ cần làm
2. Hiện trạng
3. Vấn đề chức năng (P1–P19)
4. Rà soát UI/UX hiện tại (U1–U9)
5. Spec và thị trường
6. Định hướng và nguyên tắc
7. Thiết kế chức năng
8. Thiết kế UI/UX — từng màn hình
9. Dữ liệu, API, migration
10. An toàn
11. Giai đoạn, việc theo file, tiêu chí nghiệm thu
12. Kiểm thử
13. Cần bạn quyết định
14. Rủi ro, triển khai, đo lường
15. Nguồn

---

## 0. Tóm tắt

**MCP Servers cho agent dùng tool của hệ thống khác** (Linear, Notion, Sentry, Stripe, GitHub, server nội bộ…) mà không phải viết Custom Tool. Đây là cách phổ biến nhất hiện nay để nối agent với công cụ bên ngoài.

**Kết luận chính: tính năng chạy được rất hẹp và có lỗ hổng an toàn.**

1. **Client MCP hỏng với hầu hết server** [thử]. Thử với server tham chiếu của SDK chính thức:
   - *Streamable HTTP* chế độ stateful (mặc định của SDK): **400** ngay sau `initialize`, vì client không gửi lại `Mcp-Session-Id`;
   - *SSE*: **luôn hỏng** (đọc kết quả từ phản hồi POST, trong khi kết quả nằm trên luồng SSE) — mà SSE lại **là lựa chọn mặc định** trong form;
   - chỉ Streamable HTTP chế độ stateless là chạy được.
   - Client còn dùng giao thức 2025-03-26, không gửi `Accept`, `MCP-Protocol-Version`, `Mcp-Method`, `Mcp-Name` [spec].
2. **Một tên server có dấu cách làm hỏng mọi run** của agent dùng tool của nó ("The AI provider rejected the request") [thử]. **Đổi tên server làm tool âm thầm biến mất khỏi agent** (run vẫn "success" nhưng không còn tool) [thử].
3. **Không có lớp tin cậy cho tool bên ngoài:**
   - mọi tool tìm được **bật sẵn**, kể cả tool xoá dữ liệu;
   - mô tả tool (đi thẳng vào prompt của model) được **cập nhật âm thầm** mỗi lần Discover — đúng kiểu tấn công *rug pull*;
   - một mô tả "đầu độc" hiện nguyên văn, không có cảnh báo [UI][thử].
4. **Lộ thông tin bí mật:** header tự đặt (thường chứa khoá) **lưu dạng chữ thường** và **trả về cho mọi người xem server**, kể cả thành viên tổ chức [code]. Kiểu xác thực Basic **không được áp lúc chạy** [code].
5. **Không có OAuth**, nên không nối được với phần lớn server từ xa phổ biến (Linear, Notion, Sentry, Stripe, GitHub, Atlassian đều dùng OAuth 2.1) [nguồn].
6. **UI:**
   - bắt người dùng chọn transport (và mặc định là loại hỏng);
   - header nhập dạng JSON thô;
   - thêm server xong vẫn phải tự đi Discover;
   - không có trạng thái sống / lỗi ở danh sách, không có "đang dùng ở đâu", không có thông tin rủi ro của tool;
   - các nút chỉ có icon và công tắc không có nhãn (axe).

**Dữ liệu dev:** 2 server (1 đã xoá, 1 đang lỗi), **0 agent dùng tool MCP** [dữ liệu]. Thay đổi lớn bây giờ gần như không ảnh hưởng ai.

**Đề xuất — 5 giai đoạn, khoảng 9–11 ngày:**
- **MC0 — làm cho chạy đúng:** client theo spec (tương thích ngược), tên tool ổn định, Basic lúc chạy, header bí mật, các lỗi nhỏ (~2,5 ngày).
- **MC1 — lớp tin cậy:** tool mới tắt sẵn, lưu và hiện annotation, ghim định nghĩa tool và duyệt khi thay đổi, mặc định "hỏi trước" (~2 ngày).
- **MC2 — UI/UX mới:** danh sách có trạng thái, luồng thêm server từng bước (tự nhận transport, Test, chọn tool), trang server có tab (~2,5 ngày).
- **MC3 — kết nối OAuth 2.1 và header từ Secrets, kiểm tra sức khoẻ định kỳ** (~2,5 ngày).
- **MC4 — "Đang dùng", số liệu, xoá khi đang dùng, danh mục server được kiểm chứng** (~1,5 ngày).
- **MC5 — để sau:** resources / prompts, kết nối OAuth theo từng người, MCP Apps.

## 1. MCP Servers để làm gì — người dùng và việc họ cần làm

| Ai | Việc cần làm | Hôm nay |
|---|---|---|
| **Người dùng cá nhân (Pro)** | Cho agent đọc / ghi Linear, Notion, GitHub… mà không viết code | Server phổ biến cần OAuth → **không nối được**; nhập tay thì phải biết transport, và loại mặc định thì hỏng |
| **Owner / admin tổ chức** | Nối một lần cho cả tổ chức; kiểm soát tool nào agent được dùng; biết khi server lỗi | Mọi tool bật sẵn; không biết agent nào dùng; lỗi chỉ thấy khi tự mở tab Tools |
| **Thành viên** | Dùng tool đã được nối trong agent của mình | Thấy cả header (có thể chứa khoá) của server tổ chức |
| **Người viết server MCP nội bộ** | Nối server công ty (header / token) | Chạy được nếu server stateless và tên không có dấu cách |

**Thước đo thành công:**
- nối được server OAuth phổ biến trong dưới 1 phút;
- 0 run hỏng vì tên tool;
- mọi thay đổi định nghĩa tool đều phải qua duyệt;
- có agent thật dùng tool MCP (§14).

## 2. Hiện trạng [code]

| Thành phần | Ở đâu | Cách hoạt động |
|---|---|---|
| Dữ liệu | `models/mcp_server.py` | `mcp_servers`: name, url, transport (sse / streamable_http), `auth_type` (none / bearer / api_key / basic), `auth_config_encrypted`, **`headers` JSONB dạng chữ thường**, `is_active` (xoá mềm), `last_discovered_at`, `last_error`, `org_id`. `mcp_server_tools`: name, description, input_schema, `is_enabled` (mặc định **true**). Unique `(user_id, name)` — **tính cả server đã xoá mềm** |
| API | `api/v1/mcp_servers.py` | CRUD; `POST /discover` (đồng bộ tool: thêm, sửa mô tả / schema, xoá); `POST /test` (initialize + tools/list); bật / tắt từng tool. Free không được thêm; giới hạn 3 / 10 / 25 server **theo tier cá nhân của người tạo** |
| Client | `tools/mcp_client.py` | httpx tự viết; chặn SSRF kèm ghim IP (`resolve_pinned`). Mỗi lần gọi tool: tạo client mới → `initialize` → `notifications/initialized` → `tools/call` (**3 request**); không timeout tổng; **giao thức cố định 2025-03-26** |
| Lúc chạy | `tools/registry.py` | Tên tool `mcp_{server.name}_{tool.name}`. Nạp tool: query mọi tool của phạm vi `.limit(200)` rồi mới lọc. Header xác thực dựng lại **trùng code** với API, nhưng **thiếu Basic** |
| Executor | `tools/mcp_tool_executor.py` | Gom `content`: text giữ nguyên, image thành `[Image: …]`, resource thành `[Resource: uri]`; bỏ qua `structuredContent` |
| Phạm vi | `core/org_scope.usable` | Đúng luật ORG_PLAN: agent của tổ chức dùng server của tổ chức, agent cá nhân dùng server cá nhân |
| An toàn sẵn có | `tools/dry_run.py`, `core/marketplace_safety.py`, guardrails | Eval dùng dry run (tool MCP coi như có tác dụng bên ngoài); Gallery coi MCP là "acts outside"; guardrails quét injection trong **kết quả** tool |
| Giao diện | `pages/mcp-servers/{index,new,[id]}.vue`, `components/mcp-server/*` (5 file) | Danh sách thẻ; form (Name, URL, Transport, Auth Type, Headers JSON, Whose); trang chi tiết với 3 nút tab Configuration / Tools / Test |
| Admin | `api/admin/mcp_servers.py`, `pages/admin/mcp-servers.vue` | Xem / tắt server của người dùng |

## 3. Vấn đề chức năng

| # | Vấn đề | Bằng chứng | Mức |
|---|---|---|---|
| P1 | **Streamable HTTP stateful hỏng:** không gửi lại `Mcp-Session-Id` → server trả 400 ngay sau `initialize` (đây là mặc định của SDK chính thức) | [thử] log server: `POST /mcp 200` rồi `400`, `400` | **Cao** |
| P2 | **SSE luôn hỏng:** POST trả `202 Accepted`, kết quả đi qua luồng SSE, nhưng client đọc JSON từ phản hồi POST → `JSONDecodeError`. SSE còn là **mặc định của form** | [thử] | **Cao** |
| P3 | **Lệch spec:** thiếu `Accept: application/json, text/event-stream` (MUST), `MCP-Protocol-Version` (MUST từ 2025-06-18), `Mcp-Method` / `Mcp-Name` (MUST ở 2026-07-28), `x-mcp-header` (client MUST hỗ trợ); giao thức cố định 2025-03-26; không xử lý server chỉ nói 2026-07-28 (không có `initialize`) | [code][spec] | **Cao** |
| P4 | **Tên tool ghép từ tên server:** tên có dấu cách / ký tự lạ / dài hơn 64 → nhà cung cấp LLM **từ chối cả run** | [thử] `mcp_Helpdesk 220835_search_articles` → "The AI provider rejected the request" | **Cao** |
| P5 | **Đổi tên server làm tool biến mất khỏi agent** mà không ai biết: run vẫn "success", model tự quay sang tool khác | [thử] đổi "Helpdesk 220835" → "helpdesk", agent vẫn giữ tên cũ, run không có tool MCP | **Cao** |
| P6 | **Auth Basic không áp lúc chạy:** Test / Discover có `Authorization: Basic`, nhưng `registry._load_mcp_tools` chỉ dựng bearer / api_key | [code] | **Cao** |
| P7 | **Header tự đặt lộ:** lưu chữ thường trong JSONB, `GET /mcp-servers/{id}` trả `headers` cho **mọi người xem được** (kể cả thành viên của server tổ chức). Người dùng thường để khoá trong header | [code] `McpServerDetailOut.headers` | **Cao** |
| P8 | **Không có lớp tin cậy cho tool:** tool mới (kể cả `destructiveHint`) **bật sẵn**; Discover **ghi đè mô tả / schema** mà không báo (rug pull); mô tả "đầu độc" hiện nguyên văn; không giới hạn độ dài mô tả / schema | [thử][UI][code] | **Cao** (an toàn) |
| P9 | **Không có OAuth:** không nối được với Linear, Notion, Sentry, Stripe, GitHub, Atlassian… | [nguồn] | **Cao** (giá trị) |
| P10 | **Bỏ qua annotation** (`readOnlyHint`, `destructiveHint`…); trong hộp chọn của agent, tool MCP **không có nhãn "Acts outside"** như tool sẵn có; không mặc định "hỏi trước" | [UI][code] | Trung bình |
| P11 | `registry._load_mcp_tools`: `.limit(200)` **trước** khi lọc tool được yêu cầu (không có thứ tự) → phạm vi có nhiều tool có thể âm thầm thiếu tool | [code] | Trung bình |
| P12 | **Xoá server đang được dùng:** agent giữ tên tool chết, âm thầm chạy thiếu tool | [code] | Trung bình |
| P13 | **Hiệu năng:** 3 request cho mỗi lần gọi tool, không dùng lại kết nối trong một run, không cache danh sách tool | [thử] log | Trung bình |
| P14 | **Không kiểm tra sức khoẻ:** lỗi chỉ ghi khi Discover; token hết hạn hay server chết chỉ lộ ra khi run lỗi; không báo ai | [code] | Trung bình |
| P15 | **Tổ chức:** chặn Free và hạn mức tính theo **tier / người tạo**, không theo tổ chức (PENDING_DECISIONS B2); trùng tên chỉ kiểm theo người tạo | [code] | Trung bình |
| P16 | Unique `(user_id, name)` tính cả server đã xoá mềm → **tạo lại một tên đã xoá bị 409** "already exists" mà người dùng không thấy server nào như vậy | [code] | Thấp |
| P17 | **Kết quả:** ảnh chỉ còn chữ `[Image: …]`; bỏ `structuredContent`, `resource_link`; không giới hạn kích thước luồng SSE | [code] | Thấp |
| P18 | Tạo server **không tự Discover**; header nhập JSON thô; người dùng phải tự chọn transport | [UI] | Thấp (UX) |
| P19 | `discover` xoá tool không còn trên server → agent mất tool đó âm thầm (giống P12) | [code] | Thấp |

**Đã kiểm, không phải vấn đề:**
- Chặn SSRF và ghim IP chống DNS rebinding (và cả URL phiên do server trả về).
- Bí mật xác thực được mã hoá AES-GCM.
- `sanitize_error` khi lưu `last_error`.
- Phạm vi lúc chạy theo agent (`usable`).
- Eval dùng dry run cho tool MCP.
- Guardrails quét injection trong kết quả tool.
- Rate limit các endpoint.
- Viewer không thấy server của tổ chức (`seen_org`).
- Mobile 390px không cuộn ngang [UI].

## 4. Rà soát UI/UX hiện tại [UI]

Tài khoản demo (Pro), 1440 và 390px, axe WCAG 2.2 AA. Server rà soát có 5 tool: 2 read-only, 1 tạo, 1 xoá (destructive), 1 tool có mô tả "đầu độc".

| # | Màn hình | Vấn đề | Mức |
|---|---|---|---|
| U1 | Danh sách | Thẻ chỉ ghi "Not discovered · 0" mà **không có bước tiếp**; huy hiệu transport chữ khoảng 9px; không có trạng thái sống / lỗi, không biết của ai, không biết bao nhiêu agent dùng. axe: nút "Add Server" thiếu tương phản | Cao |
| U2 | Thêm server | **Bắt chọn Transport**, mặc định **SSE** (loại đang hỏng), kèm câu giải thích sai ("SSE for long-lived connections…"); Headers là ô **JSON thô**; không có Test trước khi lưu; lưu xong quay về danh sách với 0 tool; không giải thích MCP là gì; không có gợi ý server phổ biến | Cao |
| U3 | Chi tiết | URL hiện chữ thường; 3 "tab" là nút (không phải tablist); **nút xoá và link quay lại không có nhãn** (axe button-name, link-name); nút Save thiếu tương phản | Trung bình |
| U4 | Tools | **5/5 tool bật sẵn**, kể cả `delete_ticket`; **mô tả "đầu độc" hiện nguyên văn** mà không cảnh báo; **5 công tắc không có nhãn** (axe); không biết tool nào chỉ đọc / ghi / xoá; schema chỉ xem dạng JSON; không có số lần gọi | Cao |
| U5 | Test | Tab riêng; kết quả chỉ là danh sách tên tool; không phân biệt lỗi mạng / xác thực / giao thức | Thấp |
| U6 | Lỗi | "Last discovery error" chỉ nằm trong tab Tools; danh sách không báo gì | Trung bình |
| U7 | Hộp chọn tool của agent | Nhóm "MCP · HELPDESK 220835" có tên và mô tả, nhưng **không có nhãn "Acts outside"** (tool sẵn có thì có); không biết server có đang lỗi không | Trung bình |
| U8 | Agent sau khi đổi tên / xoá server | Tool chết vẫn hiện trong danh sách tool đã chọn, nhưng **chỉ là tên thô** (`mcp_Helpdesk 220835_search_articles`), **không có dấu hiệu là đã hỏng**; run vẫn "success" mà không có tool đó | Cao |
| U9 | Hộp xoá server | "All discovered tools from this server will be removed from your agents" — **sai**: agent giữ tên chết, không có gì được gỡ | Trung bình |

**Đúng và giữ lại:**
- trang Free giải thích rõ là cần gói Pro;
- ghi rõ "View only" với server của tổ chức;
- mobile không cuộn ngang.

## 5. Spec và thị trường

**Spec MCP 2026-07-28** [spec]:
- **Không còn phiên làm việc và bước bắt tay:** bỏ `initialize`, bỏ `Mcp-Session-Id`; mỗi request mang phiên bản giao thức trong `_meta`; thêm `server/discover`.
- **Header:** mỗi POST phải có `Accept`, `MCP-Protocol-Version`, `Mcp-Method`, và `Mcp-Name` (với tools/call). Client **MUST** hỗ trợ `x-mcp-header`.
- **SSE:** HTTP+SSE chính thức bị deprecated.
- **Tương thích ngược:** gửi request kiểu mới trước; nếu 400 / 404 / 405 mà body không phải lỗi JSON-RPC kiểu mới thì lùi về `initialize` (2025-03-26 → 2025-11-25, có phiên làm việc); nếu vẫn hỏng thì thử GET để tìm server SSE cũ.
- **Tool:**
  - tên **SHOULD** chỉ gồm `[A-Za-z0-9_.-]`, tối đa 128 ký tự; client gom tool từ nhiều server **SHOULD** thêm tiền tố định danh server;
  - client **MUST** coi annotation là không đáng tin trừ khi server được tin;
  - **SHOULD** có người trong vòng lặp, hiển thị rõ tool nào được đưa cho model, và hỏi xác nhận với thao tác nhạy cảm;
  - kết quả có `structuredContent`, image, audio, `resource_link`, `isError`; `tools/list` có `ttlMs` để cache.
- **OAuth:**
  - đăng ký client bằng **Client ID Metadata Document**; DCR bị deprecated nhưng vẫn dùng được;
  - PKCE;
  - kiểm `iss`;
  - credential gắn với issuer.

**Thị trường [nguồn]:**
- **Claude (connectors):** chủ yếu nối bằng OAuth; người dùng bật / tắt từng tool; quyền "luôn cho phép" / "hỏi mỗi lần"; với Team / Enterprise thì admin thêm connector, còn từng người tự kết nối tài khoản của họ.
- **OpenAI Responses (remote MCP / connectors):** `allowed_tools` để chỉ nhập một phần tool; `require_approval` mặc định là **hỏi trước khi gửi dữ liệu**; tài liệu cảnh báo server độc có thể lấy dữ liệu từ mọi thứ trong context.
- **Bảo mật (CSA, MCP-38, nhiều bài về rug pull):** ghim hash định nghĩa tool, chặn hoặc cách ly khi định nghĩa đổi cho tới khi được duyệt lại; coi mọi nội dung tool trả về là không đáng tin; danh sách server được phép.
- **Server từ xa phổ biến:** Stripe, Sentry, Linear, Notion, GitHub, Atlassian đều có OAuth 2.1 [nguồn: danh mục bên thứ ba]. **URL cụ thể phải kiểm lại trên tài liệu của từng hãng trước khi đưa vào danh mục (MC4).**

→ Bài học: **tự nhận transport**, **OAuth là đường chính**, **tool tắt sẵn và chỉ bật cái cần**, **hỏi trước với tool ghi**, **duyệt lại khi định nghĩa đổi**.

## 6. Định hướng và nguyên tắc

1. **Đúng spec, tương thích ngược.** Người dùng chỉ dán URL; app tự nhận server thuộc thế hệ nào (2026-07-28 / 2025-xx có phiên / SSE cũ) và **không bao giờ bắt chọn transport**.
2. **Tool bên ngoài là đầu vào không đáng tin.** Tắt sẵn; chỉ bật khi một người duyệt; định nghĩa đã duyệt được ghim, đổi thì phải duyệt lại; tool không chỉ đọc thì **mặc định hỏi trước**.
3. **Định danh ổn định.** Tên tool đưa cho model không phụ thuộc tên hiển thị; đổi tên không làm hỏng gì.
4. **Bí mật luôn là bí mật.** Header chứa khoá được mã hoá hoặc lấy từ Secrets; không bao giờ trả giá trị về trình duyệt; thành viên chỉ thấy tên header.
5. **Không âm thầm.** Server lỗi, token hết hạn, tool đổi định nghĩa, tool chết trong agent — người quản lý được báo, giao diện hiện rõ.
6. **Hình thức nhất quán** với Prompt Library / Gallery: `rounded-2xl`, `.primary-aa`, câu chữ ngắn, **sạch axe** và **không cuộn ngang ở 390px**.

## 7. Thiết kế chức năng

### 7.1 Client theo spec (P1–P3, P13, P17)

- **Lớp transport mới** `tools/mcp/transport.py`, với hai đường (Q1):
  - **(A) Đề xuất:** dùng **SDK `mcp` chính thức** (ghim phiên bản) cho phần giao thức, cắm vào một `httpx.AsyncClient` của mình có **transport ghim IP và chặn SSRF**, giới hạn kích thước, timeout. Lý do: spec vừa đổi rất lớn (2026-07-28), phần tương thích ngược, đàm phán phiên bản và OAuth client đều phức tạp; SDK được cập nhật theo spec.
  - **(B)** Tự viết tiếp: phải tự làm ba thế hệ giao thức và OAuth.
  - **Spike 0,5 ngày ở MC0 để kiểm (A)** trước khi làm: SDK client có nói được 2026-07-28 và lùi về bản cũ không, và có cho truyền `httpx` client của mình không.
- **Nhận thế hệ server một lần khi thêm hoặc test,** rồi lưu lại: `protocol_version` và `transport_kind` = `modern` | `legacy_session` | `legacy_sse`. Người dùng không chọn; cột `transport` cũ chỉ còn là gợi ý.
- **Trong một run, mỗi server chỉ khởi tạo một lần** (giữ phiên với `legacy_session`), dùng lại cho mọi lần gọi tool; đóng khi run xong.
- **Cache `tools/list`** theo `ttlMs` (mặc định 5 phút).
- **Header bắt buộc:** `Accept`, `MCP-Protocol-Version`, `Mcp-Method`, `Mcp-Name` (base64 khi cần), `x-mcp-header` → `Mcp-Param-*`. Tool có `x-mcp-header` sai luật thì bị loại kèm log (MUST).
- **Kết quả:**
  - `text` → nội dung;
  - `structuredContent` → JSON (đã kiểm theo `outputSchema` nếu có);
  - `image` → lưu thành attachment của run (≤ 5 MB) và đưa ảnh vào cho model có vision, nếu không thì mô tả;
  - `resource_link` → tên + URI;
  - `isError` → lỗi tool để model tự sửa;
  - giới hạn tổng 5 MB cho cả JSON lẫn luồng SSE; timeout tổng mỗi lần gọi là 60 giây.

### 7.2 Tên tool ổn định (P4, P5)

- Tên đưa cho model: **`mcp_<handle>_<tool>`**, trong đó `handle` = 6 ký tự a–z0–9 sinh ngẫu nhiên lúc tạo server, **không bao giờ đổi**.
  - Phần `<tool>` được lọc về `[A-Za-z0-9_-]`; nếu tổng dài hơn 64 thì cắt và thêm 6 ký tự hash.
  - Ví dụ: `mcp_k3x9qa_search_articles`.
- Tên hiển thị vẫn là "search_articles · Helpdesk".
- `agents.tools` lưu tên ổn định. Migration đổi mọi tham chiếu cũ `mcp_{name}_{tool}` sang tên mới; trên dev hiện có 0 tham chiếu.
- Mô tả tool đưa cho model có thêm tiền tố "(from MCP server Helpdesk)" để model biết nguồn.

### 7.3 Lớp tin cậy cho tool (P8, P10, P19)

- **Discover lần đầu:** mọi tool ở trạng thái **`new` — tắt**. Người quản lý xem từng tool (mô tả, tham số, annotation, cờ cảnh báo) rồi bật.
- **Ghim:** khi bật, lưu `approved_hash` = sha256(name + description + inputSchema + outputSchema + annotations).
- **Discover lại** (thủ công, định kỳ, hoặc khi server báo `list_changed`):
  - hash đổi → tool chuyển sang **`changed`**, **tạm tắt** (Q4); người quản lý được báo, xem diff, rồi **Duyệt thay đổi** hoặc giữ tắt;
  - tool biến mất khỏi server → **`gone`**, không xoá dòng để agent không âm thầm mất tool;
  - tool mới → `new` (tắt).
- **Cờ cảnh báo khi xem tool** (không chặn, chỉ hiện rõ):
  - mô tả dài hơn 2.000 ký tự hoặc schema lớn hơn 20 KB (cắt khi đưa cho model);
  - `guardrails.scan_injection` bắt được câu kiểu "ignore previous", "do not tell the user", thẻ `<IMPORTANT>`;
  - nhắc tới tool khác hoặc tới việc gửi dữ liệu đi;
  - URL lạ trong mô tả.
- **Annotation** được lưu và hiện ra, nhưng **coi là không đáng tin** (MUST của spec). Phân loại: **Chỉ đọc** (`readOnlyHint`) / **Có thể ghi** / **Có thể xoá** (`destructiveHint`) / **Ra ngoài** (`openWorldHint`).
- **Hỏi trước (Q3):** khi thêm một tool MCP vào agent, tool đó vào danh sách "Ask before" của agent, **trừ khi** người quản lý server đã đánh dấu tool là *Chỉ đọc — chạy không cần hỏi* (người đánh dấu tự chịu trách nhiệm, chứ không dựa vào annotation của server).
- Trong hộp chọn tool của agent, tool MCP luôn có nhãn **Acts outside**, cộng thêm nhãn rủi ro.

### 7.4 Xác thực và bí mật (P6, P7, P9)

- **Một hàm dựng header duy nhất** cho Test / Discover / lúc chạy, gồm cả Basic (sửa P6).
- **Header tự đặt:** mỗi giá trị là *chữ thường không bí mật* hoặc tham chiếu **`{{SECRET_NAME}}` tới Secrets** của cùng phạm vi; giá trị nhập trực tiếp được mã hoá. API chỉ trả **tên** header (`"X-Org-Id": "•••"`); không trả giá trị cho bất kỳ ai.
- **OAuth 2.1 (MC3):**
  - Khi thêm URL, app gọi thử; nhận `401` kèm `WWW-Authenticate: Bearer resource_metadata=…` thì biết server cần OAuth.
  - Đọc *protected resource metadata* → *authorization server metadata*.
  - Đăng ký client bằng **CIMD**: `client_id` là URL tài liệu của Heedpilot, ví dụ `https://<app>/.well-known/mcp-client.json`; lùi về DCR nếu server không hỗ trợ CIMD.
  - PKCE S256; `resource` = URL server; kiểm `iss` khi có.
  - Lưu `access_token` / `refresh_token` mã hoá, gắn theo issuer; tự refresh trước khi hết hạn.
  - Token mất hiệu lực → trạng thái **Needs sign-in** và báo người quản lý.
- **Mô hình kết nối (Q5):**
  - server của tổ chức: **một kết nối chung do owner/admin đăng nhập** — mọi run của agent tổ chức dùng tài khoản đó; giao diện ghi rõ "Connected as linear@acme.com";
  - server cá nhân: tài khoản của chính người đó;
  - kết nối theo từng người dùng để sau (MC5).

### 7.5 Sức khoẻ và thông báo (P14)

- Trạng thái server: `connected` | `needs_sign_in` | `error` | `tools_changed` | `never_checked`. Lưu `last_checked_at`, `last_ok_at`, `last_error`, `protocol_version`.
- **Kiểm tra định kỳ** bằng beat (6 giờ một lần, có khoá phân tán), chỉ với server còn agent dùng: một lần `tools/list`.
- **Lỗi lúc chạy** cũng cập nhật trạng thái, kèm debounce.
- **Thông báo** người quản lý server khi chuyển sang lỗi / cần đăng nhập / tool đổi, mỗi server tối đa một lần mỗi ngày.

### 7.6 "Đang dùng" và vòng đời (P12, P15, P16)

- `GET /mcp-servers/{id}/usage`:
  - agent dùng tool của server (chỉ nêu tên agent mình được dùng);
  - số lần gọi, số lỗi, độ trễ trung vị của từng tool trong 30 ngày, lấy từ `runs.steps[].tool_calls`. Có thể cần bảng `tool_call_stats` theo ngày nếu chậm — đo trước khi làm.
- **Xoá server đang dùng (Q9):**
  - mặc định trả 409 kèm danh sách agent;
  - `?detach=true` gỡ tool của server khỏi các agent đó (kèm phiên bản agent và thông báo), rồi mới xoá mềm.
- **Tool chết trong agent:** khi lưu agent → 422; trang agent hiện chip "Unavailable" màu đỏ; lúc chạy ghi một dòng `missing_tools` vào run (thay cho im lặng).
- Unique tên = **partial index** `WHERE is_active`, theo phạm vi: `(user_id, name)` với server cá nhân, `(org_id, name)` với server tổ chức.
- **Hạn mức và gói theo phạm vi:** server tổ chức tính theo gói và hạn mức của tổ chức (đóng B2).

### 7.7 Danh mục server được kiểm chứng (MC4)

- Một tệp YAML trong repo (giống Official của Gallery), mỗi mục: tên, URL, kiểu xác thực, mô tả, tool nên bật, liên kết tài liệu của hãng.
- **Chỉ đưa vào sau khi chính mình đã nối thử và URL khớp tài liệu của hãng** — không lấy từ danh mục của bên thứ ba.
- Trong luồng thêm server: "Chọn từ danh mục" hoặc "Dán URL".

## 8. Thiết kế UI/UX — từng màn hình

> Wireframe thể hiện bố cục và thứ tự ưu tiên. Dùng component Nuxt UI sẵn có; mọi trang bọc `.primary-aa`.

### 8.1 Kiến trúc thông tin

```
Library ▸ MCP Servers                      /mcp-servers
  ├─ Danh sách (All | Mine | <Tổ chức>)  · trạng thái · đang dùng
  ├─ /mcp-servers/new                      ← thêm từng bước: Nguồn → Kết nối → Chọn tool
  └─ /mcp-servers/:id                      ← trang server, có tab
        ├─ Overview    (trạng thái, kết nối, đang dùng, việc cần làm)
        ├─ Tools       (duyệt / bật / hỏi trước, tool thay đổi, cờ cảnh báo)
        ├─ Connection  (URL, đăng nhập OAuth / token / header từ Secrets, Test)
        ├─ Usage       (agent, số lần gọi / lỗi / độ trễ theo tool)
        └─ Settings    (tên, của ai, xoá)
Agent ▸ Configuration ▸ Tools               ← nhóm MCP có trạng thái server + nhãn rủi ro + "Asks before"
Run ▸ bước gọi tool                          ← "search_articles · Helpdesk (MCP)"
```

**Thuật ngữ** (UI tiếng Anh):
- **Server**;
- **Connected / Needs sign-in / Error / Tools changed** (trạng thái);
- **Read-only / Can change data / Can delete / Acts outside** (rủi ro);
- **Review**;
- **Ask before** (hỏi trước).

### 8.2 Danh sách `/mcp-servers`

```
┌ MCP Servers ─────────────────────────────────────────── [+ Add server] ┐
│ Give your agents tools from other apps (Linear, Notion, your own API…) │
│ through MCP. You choose which tools; changes to them need your review. │
│ [🔍 Search]  [All | Mine | Acme Inc]                                    │
│ ┌──────────────────────────────┐ ┌──────────────────────────────┐      │
│ │ 🟢 Linear                    │ │ 🟠 Helpdesk                   │      │
│ │ Acme Inc · Connected as      │ │ Yours · 2 tools changed       │      │
│ │ ops@acme.com                 │ │ — review before they run      │      │
│ │ 6 of 14 tools on · 2 ask     │ │ 3 of 5 tools on               │      │
│ │ ──────────────────────────── │ │ ───────────────────────────── │      │
│ │ Used by 3 agents · checked   │ │ Used by 1 agent  [Review →]   │      │
│ │ 2h ago                       │ │                               │      │
│ └──────────────────────────────┘ └──────────────────────────────┘      │
└────────────────────────────────────────────────────────────────────────┘
```

- **Thẻ:** tên + chấm trạng thái (kèm chữ, không chỉ dựa vào màu); của ai; dòng trạng thái (Connected as… / Needs sign-in / Error: lý do ngắn / N tools changed); "X of Y tools on · Z ask"; chân thẻ "Used by N agents · checked …".
- Trạng thái cần làm có **nút hành động** ngay trên thẻ: *Review*, *Sign in again*, *See error*.
- **Trạng thái:**
  - **Rỗng:** một câu giải thích + "Add server" + 3 gợi ý từ danh mục (sau MC4);
  - không khớp lọc;
  - skeleton khi tải;
  - lỗi tải, kèm Try again.
- Chữ nhỏ nhất 12px; sửa U1.

### 8.3 Thêm server `/mcp-servers/new` (3 bước, sửa U2)

```
① Source        ② Connect                ③ Choose tools
┌──────────────────────────────────────────────────────────────────────┐
│ ① Where is the server?                                               │
│   (• Paste its URL)  ( From the directory ▾ )                        │
│   URL [https://mcp.linear.app/mcp                              ]     │
│   Name [Linear            ]   Whose (• Yours  ○ Acme Inc)            │
│                                                   [Check server →]   │
├──────────────────────────────────────────────────────────────────────┤
│ ② Connect                                                            │
│   ✓ Found an MCP server (protocol 2026-07-28)                        │
│   It asks you to sign in.        [Sign in with Linear ↗]             │
│   ─ or, for servers with a token ─                                   │
│   Token  [ Use a secret ▾  LINEAR_TOKEN ]  ( Header: Authorization ) │
│   Extra headers  [+ Add header]  name [X-Team]  value [secret ▾/text]│
├──────────────────────────────────────────────────────────────────────┤
│ ③ Choose tools (14 found) — all start off                            │
│   [Turn on read-only ones]                                           │
│   ☐ list_issues     Read-only                                        │
│   ☐ create_issue    Can change data   ⓘ asks before running          │
│   ☐ delete_issue    Can delete        ⓘ asks before running          │
│   ☐ export_all      ⚠ Its description tells the model to do other    │
│                       things — check it before turning it on         │
│                                         [Back]  [Add server]         │
└──────────────────────────────────────────────────────────────────────┘
```

- **Bước 1:** dán URL hoặc chọn từ danh mục; không có ô Transport. "Check server" gọi `POST /mcp-servers/probe` (chưa lưu gì) để nhận thế hệ server và xem nó có cần OAuth không.
- **Bước 2:**
  - OAuth: mở cửa sổ đăng nhập; quay về thì hiện ✓ "Connected as …";
  - token / header: chọn từ **Secrets** (mặc định) hoặc nhập trực tiếp (được mã hoá); header nhập theo từng dòng tên / giá trị, không còn JSON.
- **Bước 3:** danh sách tool tắt sẵn, kèm nhãn rủi ro và cờ cảnh báo; nút "Turn on read-only ones"; tool có cờ thì cần bấm mở rồi mới bật được.
- Lỗi ở mỗi bước giải thích được: "Couldn't reach it (DNS / timeout)", "It isn't an MCP server", "Sign-in failed", "The token was refused (401)".
- Rời trang khi đang làm dở thì hỏi; một bước hỏng thì không mất dữ liệu đã nhập.

### 8.4 Trang server `/mcp-servers/:id`

```
┌ ← MCP Servers ────────────────────────────────────────────────────────┐
│ 🟢 Linear                                       [Check now] [⋯]        │
│ Acme Inc · Connected as ops@acme.com · protocol 2026-07-28 · checked 2h│
│ [ Overview | Tools (14) | Connection | Usage (3) | Settings ]          │
├────────────────────────────────────────────────────────────────────────┤
│ TOOLS                                    [Check for changes]           │
│ ┌ 2 tools changed since you approved them — they're off until reviewed┐│
│ │ create_issue  description changed   [Review]                        ││
│ └──────────────────────────────────────────────────────────────────── ┘│
│ On  Tool              Risk              Runs   Ask before   Used by    │
│ [●] list_issues       Read-only         120    no           3 agents   │
│ [●] create_issue      Can change data   14     yes          2 agents   │
│ [ ] delete_issue      Can delete        –      yes          –          │
│ [ ] export_all  ⚠     —                 –      yes          –          │
│ ▸ list_issues: description · parameters (form view / JSON)             │
└────────────────────────────────────────────────────────────────────────┘
```

- **Đầu trang:** chấm trạng thái + chữ; link quay lại có nhãn; "Check now"; menu ⋯ (Delete). Tab dùng `UTabs` (ARIA tablist), hash trong URL.
- **Overview:** thẻ trạng thái (chuyện gì xảy ra, việc cần làm), kết nối, "Used by" tóm tắt, lần kiểm gần nhất.
- **Tools:**
  - bảng (dạng thẻ ở 390px); công tắc **có nhãn** "Turn on list_issues";
  - cột rủi ro, số run 30 ngày, "Ask before" (đổi được nếu là người quản lý), Used by;
  - mở một dòng để xem mô tả (cờ cảnh báo tô vàng) và **tham số dạng bảng** (tên, kiểu, bắt buộc, mô tả), cùng nút xem JSON.
- **Review thay đổi** (modal): diff mô tả và schema (dùng `lineDiff` như Prompt Library), annotation trước / sau, cờ cảnh báo mới → **Approve change** / **Keep it off**.
- **Connection:** URL (sửa được, sửa xong thì kiểm lại); đăng nhập (Connected as… · Sign in again · Disconnect); token và header (chỉ tên, giá trị "•••", nút Replace); **Test** cho kết quả rõ ràng (đến được không → nói MCP không → xác thực → số tool → thời gian).
- **Usage:** agent dùng (tên, tool nào, có hỏi trước không), số lần gọi / lỗi / độ trễ theo tool trong 30 ngày.
- **Settings:** tên (đổi tên không ảnh hưởng gì vì đã dùng handle); của ai; vùng xoá nói rõ agent nào mất tool nào (409 → "Remove its tools from N agents and delete").
- Thành viên (không quản lý): chỉ đọc, không thấy giá trị header, có câu "Only the organization's owner and admins change it".

### 8.5 Trong agent

- **Hộp chọn tool:**
  - nhóm "MCP · Linear 🟢" ghi trạng thái server (nếu server lỗi: "Error — runs won't have these tools");
  - mỗi tool có nhãn **Acts outside** + rủi ro; tool chưa duyệt không hiện;
  - chọn tool ghi thì có dòng "Asks before running (set on the server)".
- **Danh sách tool đã chọn:** tool không còn dùng được hiện chip đỏ "Unavailable — removed from Linear" với nút **Remove**, thay cho tên thô hiện nay (sửa U8).
- **Trang run:** bước gọi tool ghi "create_issue · Linear (MCP)"; tool đang chờ duyệt hiện như các tool cần phê duyệt khác.

### 8.6 Câu chữ mẫu

- **Rỗng:** "No MCP servers yet. Add one to give your agents tools from other apps — you choose which tools, and changes need your review."
- **Tool mới:** "14 tools found — all start off. Turn on the ones your agents need."
- **Thay đổi:** "create_issue changed since you approved it: it's off until you review it."
- **Cờ cảnh báo:** "Its description tells the model to do other things than this tool does. Read it before turning it on."
- **Lỗi kết nối:** "Couldn't reach https://… — it timed out after 15 s." / "It answered, but not as an MCP server." / "Sign-in expired — sign in again to keep its tools working."

### 8.7 Accessibility, responsive, hiệu năng

- **axe WCAG 2.2 AA sạch** ở mọi màn hình, 390 / 1440px, sáng / tối:
  - nút icon và công tắc có nhãn;
  - chữ ≥ 12px; `text-toned`;
  - trạng thái không chỉ dựa vào màu (có chữ);
  - bảng có `scope`; tab dùng ARIA.
- **Bàn phím:** luồng 3 bước dùng được hoàn toàn bằng bàn phím; modal Review giữ focus.
- **390px:** bảng tool thành thẻ; không cuộn ngang.
- **Hiệu năng:** danh sách lấy trạng thái, số tool bật và số agent dùng bằng một query gộp; số liệu Usage tính theo ngày nếu cần (đo trước).

## 9. Dữ liệu, API, migration

**Migration:**
- `mcp_servers`:
  - `handle varchar(8)` unique (sinh cho dòng cũ);
  - `protocol_version varchar(20)`; `transport_kind varchar(20)`;
  - `status varchar(20)`; `last_checked_at`, `last_ok_at`;
  - `headers_encrypted text` (chuyển dữ liệu từ `headers`, sau đó bỏ cột `headers`);
  - `oauth_issuer`, `oauth_token_encrypted`, `oauth_expires_at`, `oauth_account`.
- Bỏ unique `uq_mcp_servers_user_name`, thay bằng partial index `WHERE is_active` theo phạm vi.
- `mcp_server_tools`:
  - `state varchar(12)` (`new` | `approved` | `changed` | `gone`);
  - `approved_hash char(64)`; `current_hash char(64)`; `annotations jsonb`; `output_schema jsonb`; `flags jsonb`;
  - `ask_before bool default true` (Q3); `title`;
  - dòng cũ: `approved` nếu đang bật (dev: 6 tool của server đang lỗi).
- `agents.tools`: đổi `mcp_{name}_{tool}` → `mcp_{handle}_{tool}` (dev: 0 tham chiếu).

**API (thêm hoặc đổi):**

| Phương thức | Đường dẫn | Ghi chú |
|---|---|---|
| POST | `/mcp-servers/probe` | URL (+ auth tạm) → thế hệ server, có cần OAuth không, danh sách tool (không lưu gì); chặn SSRF, rate limit |
| POST | `/mcp-servers` | Thêm `tools_on: [...]`; không còn `transport` bắt buộc; header theo dạng `{name: {secret: "X"} \| {value: "…"}}` |
| POST | `/mcp-servers/{id}/oauth/start` → redirect; GET `/mcp-servers/oauth/callback` | PKCE, state ký, CIMD |
| POST | `/mcp-servers/{id}/check` | Kiểm ngay (thay cho /test và /discover) |
| POST | `/mcp-servers/{id}/tools/{tool}/review` | `approve` \| `keep_off` |
| PATCH | `/mcp-servers/{id}/tools/{tool}` | `is_enabled`, `ask_before` |
| GET | `/mcp-servers/{id}/usage` | Agent + số liệu |
| DELETE | `/mcp-servers/{id}?detach=true` | 409 `MCP_SERVER_IN_USE` nếu không có detach |
| GET | `/.well-known/mcp-client.json` | Client ID Metadata Document của Heedpilot |

## 10. An toàn

| Đe doạ | Lớp chặn |
|---|---|
| Tool "đầu độc" (mô tả ra lệnh cho model) | Tắt sẵn; cờ cảnh báo khi xem; cắt độ dài; mô tả gắn nguồn; người duyệt chịu trách nhiệm |
| Rug pull (định nghĩa đổi sau khi đã tin) | Ghim hash; đổi → `changed` và tạm tắt cho tới khi duyệt; báo người quản lý |
| Tool ghi / xoá chạy không ai biết | Mặc định *Ask before*; nhãn rủi ro; dry run trong eval (đã có) |
| Lộ khoá trong header | Mã hoá; header lấy từ Secrets; API không bao giờ trả giá trị |
| SSRF / DNS rebinding | Giữ `resolve_pinned` cho **mọi** request (cả request của SDK, qua transport của mình); cả endpoint OAuth của server |
| OAuth: đánh cắp code, nhầm issuer | PKCE S256; `state` ký và gắn người dùng; kiểm `iss`; token gắn issuer; redirect URI cố định |
| Kết quả tool chứa injection | Guardrails (đã có) + kết quả bọc trong khối dữ liệu |
| Server chậm hoặc trả về lớn để làm nghẽn | Timeout 60 giây mỗi lần gọi; giới hạn 5 MB; số lần gọi theo `max_steps` |
| Thành viên dùng kết nối OAuth của tổ chức để đọc dữ liệu ngoài phạm vi | Agent tổ chức chỉ do owner/admin hoặc người được chia sẻ quyền quản lý cấu hình; ghi audit việc bật tool và duyệt thay đổi |

## 11. Giai đoạn, việc theo file, tiêu chí nghiệm thu

Mỗi giai đoạn: làm → test Postgres + test đột biến → **test tích hợp với server MCP thật** (SDK chính thức: 2026-07-28, 2025-11-25 stateful, stateless, SSE cũ) → E2E thao tác thật bằng tài khoản demo → axe 390 / 1440 → rà soát bảo mật → commit.

### MC0 — làm cho chạy đúng (~2,5 ngày)

- **Spike Q1** (SDK hay tự viết), 0,5 ngày.
- `tools/mcp/transport.py` (+ `client.py`): ba thế hệ, header bắt buộc, giữ phiên (`legacy_session`), lùi về SSE, kết nối dùng lại trong một run, giới hạn kích thước và thời gian, `x-mcp-header`, kết quả nhiều kiểu.
- `tools/mcp/headers.py`: một hàm dựng header (cả Basic); dùng ở API, registry và executor.
- `registry._load_mcp_tools`: lọc theo tên trong SQL (sửa `.limit(200)`); tên ổn định theo `handle`.
- Migration: `handle`, đổi tên tham chiếu trong `agents.tools`, partial unique, mã hoá `headers` (API không trả giá trị nữa).
- **Nghiệm thu:**
  - test tích hợp xanh với 4 loại server;
  - server tên "Helpdesk 220835" + agent gemini gọi được tool; đổi tên server thì vẫn gọi được;
  - Basic được áp lúc chạy;
  - `GET` không còn trả giá trị header;
  - tạo lại một tên đã xoá được.

### MC1 — lớp tin cậy (~2 ngày)

- Cột `state`, `approved_hash`, `annotations`, `flags`, `ask_before`.
- Discover đặt `new` / `changed` / `gone`; cờ cảnh báo (`scan_injection` + heuristic).
- Lúc chạy chỉ nạp tool `approved` và đang bật.
- Thêm tool MCP vào agent thì tự đưa vào approval nếu `ask_before`.
- Thông báo khi có tool đổi.
- Hộp chọn tool hiện nhãn Acts outside / rủi ro.
- **Nghiệm thu:**
  - discover lần đầu: 0 tool bật;
  - đổi mô tả trên server → tool tạm tắt, có thông báo, duyệt xong mới bật lại;
  - tool "đầu độc" có cờ;
  - agent gọi `create_ticket` thì dừng chờ phê duyệt.

### MC2 — UI/UX mới (~2,5 ngày)

- `pages/mcp-servers/index.vue` (theo §8.2);
- `new.vue` 3 bước, gọi `POST /probe` (theo §8.3);
- `[id]/index.vue` 5 tab (theo §8.4);
- component: `mcp-server/StatusPill`, `ToolTable`, `ToolReviewModal`, `HeaderRows`, `SecretPicker`, `ProbeResult`;
- hộp chọn tool và chip "Unavailable" trong agent (§8.5);
- sửa U1–U9.
- **Nghiệm thu:** E2E thêm server bằng dán URL → Check → chọn tool → agent dùng được; review một thay đổi; axe sạch; 390px không cuộn ngang.

### MC3 — OAuth, Secrets, sức khoẻ (~2,5 ngày)

- OAuth client: discovery, CIMD (+ DCR dự phòng), PKCE, callback, refresh, kiểm `iss`.
- Header lấy từ Secrets.
- Beat kiểm tra sức khoẻ; trạng thái; thông báo.
- **Nghiệm thu:**
  - test với authorization server giả lập (SDK có sẵn), gồm các ca refresh / thu hồi / sai issuer;
  - **thử thật với ít nhất một server OAuth công khai** (ghi vào pending nếu cần tài khoản);
  - token hết hạn → trạng thái "Needs sign-in" và có thông báo.

### MC4 — "Đang dùng", vòng đời, danh mục (~1,5 ngày)

- `GET /usage`; xoá khi đang dùng (409 / detach); chip tool chết; `missing_tools` trong run; hạn mức và gói theo tổ chức (đóng B2).
- Danh mục YAML gồm các server đã nối thử thật.
- **Nghiệm thu:** test Postgres + E2E.

### MC5 — để sau, khi bạn quyết

- Resources và prompts của MCP.
- Kết nối OAuth theo từng người.
- MCP Apps (UI trong hội thoại).
- `subscriptions/listen` (nhận `list_changed` ngay thay vì kiểm định kỳ).

## 12. Kiểm thử

- **Tích hợp:** dựng server bằng SDK `mcp` chính thức ngay trong test (như đã làm ở §0), chạy cả 4 loại; thêm server "độc" (mô tả đầu độc, đổi định nghĩa giữa hai lần discover, trả về 10 MB, treo 120 giây, redirect về IP nội bộ).
- **Postgres:**
  - tên ổn định và migration;
  - partial unique;
  - không trả giá trị header;
  - Basic lúc chạy;
  - phạm vi;
  - state machine của tool;
  - approval tự bật;
  - xoá khi đang dùng;
  - hạn mức theo tổ chức.
- **Đột biến** (mỗi luật an toàn ít nhất một): tool mới bật sẵn; bỏ qua thay đổi hash; trả giá trị header; thiếu Basic; nạp tool chưa duyệt lúc chạy; bỏ kiểm SSRF ở đường OAuth hoặc SDK.
- **E2E thao tác thật** bằng tài khoản demo; axe; 390px.
- **Chạy thật:** gemini gọi tool MCP; thử một server OAuth công khai (MC3).

## 13. Cần bạn quyết định

> **2026-10-22: triển khai theo các đề xuất dưới đây.** Q1 được chốt sau spike: SDK `mcp` 2.3.0 nói được cả 5 kiểu server qua transport chặn SSRF của mình (§16).

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q1 | Client: **dùng SDK `mcp` chính thức** (cắm transport chặn SSRF của mình) hay tiếp tục tự viết? | **SDK chính thức**, sau spike 0,5 ngày để xác nhận tương thích ngược và cách truyền httpx |
| Q2 | Tool mới tìm được **tắt sẵn**, người quản lý chọn bật? | **Có** |
| Q3 | Tool MCP mặc định **hỏi trước khi chạy**, trừ khi người quản lý đánh dấu "Read-only — run without asking"? | **Có** (không tin annotation của server) |
| Q4 | Tool **đổi định nghĩa** → tạm tắt tới khi duyệt lại? | **Có** |
| Q5 | Server tổ chức dùng OAuth: **một kết nối chung do owner/admin đăng nhập**, hay mỗi người tự kết nối? | **Kết nối chung** trước; theo từng người để MC5 |
| Q6 | Bỏ lựa chọn Transport trên UI, **tự nhận** (vẫn hỗ trợ SSE cũ để đọc)? | **Có** |
| Q7 | Danh mục server **trong app**, chỉ gồm server đã kiểm chứng? | **Có**, ở MC4 |
| Q8 | Gói: giữ "Free không dùng MCP", và hạn mức **theo tổ chức** cho server tổ chức (đóng B2)? | **Có** |
| Q9 | Xoá server đang dùng: 409 + "gỡ tool khỏi agent rồi xoá" (giống Prompt Library)? | **Có** |

## 14. Rủi ro, triển khai, đo lường

**Rủi ro:**
- **Spec vẫn đang đổi nhanh** (2026-07-28 vừa ra). Dùng SDK chính thức để giảm chi phí theo kịp; test tích hợp với nhiều thế hệ server.
- **SDK** có thể không cho cắm transport tuỳ ý → mất lớp chặn SSRF. Spike ở MC0 phải chứng minh được điều này; nếu không được thì chọn (B).
- **OAuth** nhiều cách hiện thực khác nhau giữa các nhà cung cấp → thử thật từng server trước khi đưa vào danh mục.
- **Đổi tên tool** trong `agents.tools`: dev có 0 tham chiếu, production chưa ra mắt.
- **Thêm ma sát** (tool tắt sẵn, hỏi trước): giảm bằng "Turn on read-only ones" và đánh dấu Read-only theo từng tool.

**Triển khai:** MC0 trước (sửa lỗi và an toàn) → MC1 → MC2 → MC3 → MC4.

**Đo lường:**
- số server ở trạng thái Connected;
- số agent dùng tool MCP;
- run lỗi vì tool MCP (mục tiêu gần 0 do tên hoặc giao thức);
- số thay đổi tool được duyệt / giữ tắt;
- thời gian từ "Add server" tới tool đầu tiên chạy.

## 15. Nguồn

- Spec MCP 2026-07-28:
  - [Key changes](https://modelcontextprotocol.io/specification/2026-07-28/changelog)
  - [Streamable HTTP](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http)
  - [Tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
  - [Blog: The 2026-07-28 Specification](https://blog.modelcontextprotocol.io/posts/2026-07-28/)
- Bảo mật:
  - [CSA — MCP Tool Poisoning](https://labs.cloudsecurityalliance.org/research/csa-research-note-mcp-tool-poisoning-ai-agent-exfiltration-2/)
  - [MCP-38 threat taxonomy](https://arxiv.org/pdf/2603.18063)
  - [SecureW2 — MCP rug pull](https://securew2.com/blog/mcp-rug-pull-attack)
  - [ReversingLabs — rug pull](https://reversinglabs.com/blog/mcp-rug-pull-attack-worries)
- OpenAI:
  - [Connectors and MCP](https://developers.openai.com/api/docs/guides/tools-connectors-mcp)
  - [Remote MCP](https://developers.openai.com/api/docs/guides/tools-remote-mcp)
- Anthropic:
  - [Custom connectors using remote MCP](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)
- Danh mục server từ xa (bên thứ ba — chỉ để tham khảo, phải kiểm lại với hãng):
  - [awesome-remote-mcp-servers](https://github.com/jaw9c/awesome-remote-mcp-servers/)
  - [mcpservers.org — remote](https://mcpservers.org/remote-mcp-servers)
- Thử nghiệm của chính mình (2026-10-21): SDK `mcp` 2.3.0, scratchpad `mcpprobe/` (server tham chiếu stateful / stateless / SSE, server "helpdesk" có tool đầu độc), `mcp_audit*.py` (rà soát UI và run thật với gemini).

## 16. Tiến độ

### MC0 — xong (2026-10-22)

**Spike Q1 → chọn SDK chính thức.** `mcp==2.3.0` (dùng `httpx2`), ghim trong `requirements.txt`. Không gói nào bị nâng cấp; FastAPI / starlette giữ nguyên. Đã thử với 5 kiểu server: 2026-07-28 stateful / stateless, 2025-11-25 (SDK 1.x) Streamable HTTP và SSE, cùng SSE của SDK 2.x. Tất cả đều nối được, gọi tool được, và lớp chặn SSRF chặn ở từng request.

**Đã làm** (`app/tools/mcp/`):
- **`transport.py`:** `PinnedTransport` cho `httpx2`. Mọi request — kể cả URL phiên do server SSE cũ trả về và các chuyển hướng cùng origin — đều được phân giải DNS, kiểm SSRF, ghim vào IP đã kiểm (Host và SNI giữ nguyên tên), và giới hạn 5 MB. Không đọc proxy từ môi trường.
- **`connection.py`:**
  - `connect()` thử Streamable HTTP trước; SDK tự đàm phán 2026-07-28 hoặc lùi về `initialize` có phiên; nếu không phải Streamable HTTP thì lùi sang SSE.
  - Lỗi có `reason`: unreachable / blocked / auth / not_mcp / protocol / timeout / too_large.
  - Văn bản lỗi được che URL và token (`_redact`); cache kết quả `server/discover`.
  - Log DEBUG của SDK (có cả tham số tool) bị tắt.
- **`naming.py`:** `mcp_<handle>_<tool>`, luôn khớp `[A-Za-z0-9_-]{1,64}`, có hash khi tên bị cắt hoặc bị đổi ký tự.
- **`headers.py`:** một hàm dựng header cho Test, Discover và lúc chạy (bearer, api_key, **basic**). Header tự đặt được mã hoá; các header của giao thức (`Mcp-*`, `Host`, `Accept`…) bị chặn.
- **`results.py`:** text, `structured_content` (không lặp lại khi đã có text), ảnh / âm thanh thành ghi chú, `resource_link`, resource nhúng; giới hạn 100.000 ký tự; `is_error` được đánh dấu.
- **`discovery.py`:** phân trang, tối đa 500 tool, giới hạn mô tả 10.000 ký tự và schema 64 KB; nhớ transport và phiên bản giao thức của server.
- **Executor:** cả lần gọi giới hạn 60 giây; lỗi trả về cho model dưới dạng "MCP tool error: …" và run vẫn tiếp tục; mô tả tool có tiền tố "[MCP server: X]" và cắt ở 2.000 ký tự.
- **Registry:** nạp tool theo `call_name` bằng SQL (hết lỗi `.limit(200)`).
- **API:**
  - `transport` mặc định `auto`, và tự về `auto` khi đổi URL;
  - tên duy nhất theo phạm vi, tính trên server còn hoạt động;
  - `header_names` thay cho giá trị header;
  - Test trả `reason`, `transport`, `protocol_version`.
- **Migration `mc0h2a3n4d5l`:** `handle`, `call_name`, mã hoá header; đổi tên tool trong `agents.tools` và `agent_versions.tools` theo phạm vi; partial unique index theo phạm vi.
- **Frontend tối thiểu:** transport "Automatic (recommended)"; header ẩn giá trị (để trống là giữ nguyên). UI mới làm ở MC2.

**Kiểm thử:**
- `tests/test_mcp_client.py`: 39 test, chạy với server thật trên cổng cục bộ (`tests/mcp_servers.py`): SDK stateful / stateless / SSE, server 2025-06-18 có phiên viết tay, các endpoint "xấu" (quá lớn, chậm, chuyển hướng sang IP metadata, HTML).
- `tests/test_mcp_servers_pg.py`: 10 test.
- Toàn bộ backend: 1556 qua.
- Đột biến 11/11 bị bắt (không lùi sang SSE, bỏ kiểm SSRF, bỏ giới hạn kích thước, thiếu Basic, giữ header dành riêng, registry nạp mọi tool, lộ giá trị header, tính cả server đã xoá khi kiểm trùng tên, không che lỗi, tên tool không an toàn, nhận tên header dành riêng).
- **E2E trên stack thật** bằng tài khoản demo (`scratchpad/mc0_e2e.py`):
  - server **stateful** (trước đây luôn 400) với tên **có dấu cách**: Automatic → Discover (2026-07-28, 5 tool, 0 lỗi 400) → agent gemini gọi `search_articles` → "3 articles about printers";
  - **đổi tên** server, agent vẫn gọi được;
  - server đã chết → model nhận "MCP tool error: Couldn't reach the server".
- Migration: chiều upgrade chạy trên dev với dữ liệu thật; chiều downgrade đã chạy nhưng chỉ trên DB test rỗng.

**Còn lại cho các giai đoạn sau:**
- URL có token trong query vẫn hiện cho thành viên — chuyển sang header / Secrets ở MC3.
- `x-mcp-header` do SDK xử lý ở tầng transport; chưa có test riêng.
- Container dev đã được cài thẳng `mcp` bằng `pip install`; lần build image sau sẽ lấy từ `requirements.txt`.


### MC1 — xong (2026-10-23)

**Đã làm:**
- **Model + migration `mc1t2r3u4s5t`:** `McpServerTool` có `title`, `output_schema`, `annotations`, `state` (new / approved / changed / gone), `current_hash`, `approved_hash`, `flags`, `ask_before` (mặc định bật); `is_enabled` mặc định tắt. Tool đã có từ trước được coi là `approved`, `approved_hash` để trống và được ghim ở lần Discover kế tiếp.
- **`tools/mcp/trust.py`:**
  - `definition` / `definition_hash`: băm tên, title, mô tả, input / output schema, annotations;
  - `flags`: chỉ thị nhắm vào model (mẫu của guardrails, ngưỡng 1 tín hiệu, thẻ kiểu `<important>`), ký tự ẩn hoặc HTML comment, nhắc tên tool khác, nói về gửi dữ liệu đi, link, mô tả dài hơn 2.000 ký tự — quét cả mô tả của từng tham số;
  - `risk`: read_only / writes / destructive, chỉ để hiển thị (annotation là lời của server).
- **Discover:**
  - tool mới → `new`, tắt;
  - tool đã duyệt mà định nghĩa khác `approved_hash` → `changed`, bị giữ lại; người quản lý server (chủ, hoặc owner / admin của tổ chức) nhận thông báo `mcp_tools_changed`;
  - định nghĩa trở về đúng bản đã duyệt → `approved` lại;
  - tool biến mất → `gone` (giữ hàng, không xoá).
- **Lúc chạy và hộp chọn:** chỉ nạp tool `approved` + đang bật (registry, `GET /tools`). `ToolOut` có `acts_outside`, `mcp_risk`, `asks_before`.
- **API `PATCH /{id}/tools/{tool_id}`:**
  - `is_enabled: true` = duyệt định nghĩa hiện tại; ghi audit `mcp_tool.approved` (kèm hash và cờ);
  - tool `gone` → 409 `TOOL_GONE`;
  - `ask_before: false` ghi audit `mcp_tool.runs_without_asking`.
- **Agent:** thêm tool MCP có `ask_before` thì tool đó vào `approval_config`. Không áp dụng khi lần lưu tự đặt approval, khi agent có steps, hoặc khi agent là step của agent khác.
- **Frontend tối thiểu:** `ToolList` có công tắc có nhãn, badge rủi ro / trạng thái, cờ cảnh báo, công tắc "Ask before running", xem tham số. Hộp chọn tool hiện nhãn "Acts outside". UI đầy đủ làm ở MC2.

**Kiểm thử:**
- `tests/test_mcp_trust_pg.py` (mới) và test đơn vị trong `tests/test_mcp_client.py`: lần Discover đầu 0 tool bật; đổi mô tả → `changed` + thông báo + không vào registry; duyệt lại → chạy được; quay về bản cũ → tự `approved`; tool "đầu độc" có đủ cờ; `gone` → 409; ask_before vào approval_config; step / tự đặt approval thì không.
- Toàn bộ backend: **1575 qua**.
- Đột biến 11/11 bị bắt (2 ca lúc đầu sống sót — chỉ có thẻ order_tag, hộp chọn lọt tool `changed` — đã thêm test).
- **E2E trên stack thật** (tài khoản demo): Discover → 5 tool `new`, đều tắt; tool đầu độc có cờ instructions (secrecy, order_tag), names_other_tools, sends_data; hộp chọn chỉ có tool đã duyệt, nhãn "Acts outside"; `approval_config` chỉ có `create_ticket`; chat dùng `search_articles` không phải hỏi.

**Còn lại:** nút xoá và link quay lại ở đầu trang server chưa có nhãn cho axe — sửa trong MC2.

### MC2 — xong (2026-10-23)

**Đã làm — backend:**
- **`POST /mcp-servers/probe`:** kiểm một server trước khi lưu (không lưu gì): đi được tới đâu (`reason`), transport, phiên bản giao thức, tên server gợi ý, thời gian; mỗi tool kèm rủi ro, cờ cảnh báo và **hash định nghĩa**.
  - Chỉ gói trả phí; 10 lần/phút; `check_ssrf` cộng transport ghim IP; 30 giây.
  - Câu trả lời có giới hạn: mô tả cắt ở 4.000 ký tự (cờ vẫn tính trên toàn văn), tham số tối đa 1 MB.
- **`POST /mcp-servers` nhận `tools_on: [{name, hash}]`:** discover ngay khi thêm; chỉ bật tool có định nghĩa **vẫn đúng hash đã xem** (server đổi giữa lúc kiểm và lúc thêm thì tool ở lại `new`); trả `tools_kept_off`. Mỗi lần bật có audit.
- **Định nghĩa đã duyệt được giữ** (`approved_def`, migration `mc2r3e4v5i6w`): tool `changed` trả `approved_definition` để so sánh. `trust.approve` là chỗ duy nhất duyệt một tool. Probe và discover dùng chung `discovery.definitions`, nên hash lúc kiểm luôn khớp hash được ghim.
- **Danh sách và trang server:** số tool (tất cả / đang bật / hỏi trước / mới / đổi khi đang bật) và `status` (error / not_checked / tools_changed / connected), tính bằng **một query gộp** (`count … FILTER`).
- **`GET /mcp-servers/tool-status?names=`:** vì sao một tool MCP của agent không chạy (off / changed / gone / server_deleted / unknown). Chỉ trả lời về server người hỏi thấy được; tối đa 50 tên.
- **`PATCH` nhận `headers_keep`:** giữ, xoá hoặc thay từng header đã lưu mà không phải nhập lại giá trị (giá trị không bao giờ trả về).
- **`GET /tools`:** `mcp_tool_name`, `mcp_server_id`, `mcp_server_error`; tên hiển thị "tool · Server (MCP)" (thấy ở trang run và thẻ phê duyệt).
- **Agent:** khi lưu, chỉ kiểm các tool **mới thêm**. Tool đã có mà ngừng chạy (server bị xoá, tool bị bỏ) không còn chặn việc lưu thay đổi khác; run vẫn bỏ qua tool đó (registry).
  - Trước đây, một server bị xoá làm agent không lưu được gì, với lỗi "Unknown or inactive tools".

**Đã làm — frontend** (sửa U1–U9):
- **Danh sách:**
  - câu giới thiệu;
  - lọc All / Mine / Tổ chức;
  - thẻ có trạng thái bằng chữ, của ai, dòng trạng thái, "X of Y tools on · Z ask first" và nút việc cần làm (Review / See error / Check it / Choose tools);
  - server cần xử lý xếp lên đầu;
  - rỗng / không khớp / skeleton / lỗi kèm Try again.
- **Thêm server — 3 bước** (`new.vue`):
  - **① URL + tên + của ai:** không còn ô Transport.
  - **② Kết nối:** từng bước được hiện rõ — đến được → nói MCP → nhận đăng nhập → số tool (`ProbeResult`). Đăng nhập: bearer / API key / Basic. Header nhập theo từng dòng (`HeaderRows`), không còn JSON.
  - **③ Chọn tool:** `ToolChoice` — tất cả tắt sẵn; tool có cờ bị khoá cho tới khi bấm "Read it"; có nút "Turn on read-only ones".
  - Đổi URL hoặc đăng nhập sau khi kiểm thì cần kiểm lại. Có "Add anyway" khi server đang lỗi. Hỏi trước khi rời trang.
- **Trang server — tab `UTabs` có hash:** Overview, Tools, Connection, Settings.
  - **Đầu trang:** link quay lại có nhãn, "Check now", menu ⋯ (Delete).
  - **Tools** (`ToolTable`): banner tool đổi; công tắc có nhãn; rủi ro / trạng thái / cờ; "Ask before"; chi tiết (mô tả, tham số dạng bảng hoặc JSON — `ToolParams`).
  - Bật một tool `changed` hoặc có cờ thì mở `ToolReviewModal`: diff mô tả / tham số / output (`lineDiff`), rủi ro trước → sau → **Approve change** / **Keep it off**.
  - **Connection:** sửa URL, đăng nhập, header; "Save and check"; Test; không xoá các chỉnh sửa đang làm khi một lần kiểm vừa xong.
  - **Settings:** đổi tên (tool vẫn chạy); vùng xoá với câu chữ đúng sự thật (sửa U9).
- **Agent:**
  - Nhóm MCP trong hộp chọn tool báo khi lần kiểm gần nhất của server lỗi.
  - Mỗi tool có nhãn rủi ro; tool chọn rồi có dòng "Asks before running".
  - Tool không còn dùng được hiện "**Unavailable: Removed from X**" / "Its server (X) was deleted" / "Changed on X — held back" (sửa U8).
  - Hộp chọn dùng checkbox gốc (UCheckbox trong form đặt input ẩn trong button: lỗi axe nested-interactive).
- **Thẻ phê duyệt** dùng tên hiển thị thay cho `mcp_<handle>_<tool>`.
- `.primary-aa` thêm màu info đạt AA.
- Bỏ `Form.vue`, `TestPanel.vue`, `ToolsTab.vue`, `ToolList.vue`, `validations/mcp-server.ts`.

**Kiểm thử:**
- `tests/test_mcp_ui_pg.py`: 15 test.
  - Probe: báo đúng; không lưu gì; cờ; auth; gói Free bị 403; không tới được địa chỉ riêng tư khi DEBUG tắt; câu trả lời nhỏ.
  - Hash của probe = hash discover ghim (kể cả title quá 200 ký tự).
  - `tools_on` chỉ bật đúng thứ đã xem; server hỏng thì giữ tắt; có giới hạn.
  - Số đếm và trạng thái; `approved_definition`.
  - `tool-status`: lý do, không lộ server người khác.
  - `/tools` có thông tin server; `headers_keep`; agent vẫn lưu được khi tool chết.
- Toàn bộ backend: **1589 qua**.
- Đột biến 13/14 bị bắt. Ca còn lại tương đương: một server vừa tạo chỉ có tool `new`.
- `utils/mcp.ts`: 29 kiểm tra (bun).
- **E2E trên stack thật** (tài khoản demo, server cần token, đổi được tool giữa chừng):
  - kiểm khi chưa có token → dừng ở "accepted the sign-in";
  - có token → 5 tool, tên được điền sẵn;
  - `summarize` bị khoá cho tới khi đọc;
  - thêm với 3 tool bật;
  - server đổi `search_articles` → "Tools changed" → Review (diff, cờ) → Approve;
  - bật `summarize` → hộp đọc → Keep it off;
  - Test; thêm header; đổi tên;
  - hộp chọn của agent;
  - server bỏ `create_ticket` → chip "Removed from …";
  - xoá server → chip "Its server … was deleted";
  - một run thật: `create_ticket` chờ phê duyệt, thẻ hiện "create_ticket · … (MCP)".
- axe sạch ở danh sách, 3 bước thêm, tab Tools, hộp chọn tool. Ngoại lệ là danh sách toast của Nuxt UI (`ol` viewport), lỗi chỉ hiện khi đang có toast — của thư viện, có từ trước.
- 390px: danh sách, Tools, Connection, Thêm đều không cuộn ngang.

**Còn lại, ngoài phạm vi MCP (có từ trước):**
- Trang agent: công tắc output schema và một công tắc khác chưa có nhãn; link quay lại chưa có nhãn; nút Save Agent thiếu tương phản.
- Trang Approvals: badge 8px và nút Approve / Reject thiếu tương phản.

**Để MC3 / MC4:**
- OAuth và header lấy từ Secrets (MC3);
- tab Usage, "Used by N agents", xoá khi đang dùng 409 / detach (MC4).

### MC3 — xong (2026-10-23)

**Đã làm — đăng nhập OAuth 2.1** (`tools/mcp/oauth.py`, migration `mc3o4a5u6t7h`):
- Luồng của SDK chờ người dùng quay lại ngay trong một lần gọi, không hợp với web app, nên luồng được tách làm hai, dựng từ các phần của SDK (discovery, kiểm metadata, đăng ký, `iss`):
  - **`POST /{id}/oauth/start`** (chỉ người quản lý server):
    - đọc protected resource metadata → authorization server metadata, kiểm issuer và kiểm `resource` khớp địa chỉ server;
    - lấy client: **CIMD** (`GET /mcp-servers/oauth/client.json`, chỉ khi `PUBLIC_API_URL` là https), không thì **DCR**;
    - PKCE S256 (từ chối server không hỗ trợ S256), `resource`, `scope`;
    - `state` dùng một lần, gắn với người bắt đầu, lưu mã hoá trong Redis 10 phút;
    - địa chỉ trang đăng nhập phải là https (http chỉ khi DEBUG).
  - **`POST /oauth/finish`** (trang `/mcp-servers/oauth/callback` gọi, rồi xoá `code` khỏi thanh địa chỉ):
    - kiểm `state` → `iss` (RFC 9207) → người này còn quản lý server;
    - đổi `code` lấy token, lưu mã hoá, gắn issuer;
    - ghi audit `mcp_server.signed_in` → discover luôn.
  - **`DELETE /{id}/oauth`:** đăng xuất (thử thu hồi refresh token, RFC 7009), ghi audit.
- **Lúc dùng:**
  - token được refresh trước khi hết hạn 2 phút; mỗi server chỉ một lần refresh tại một thời điểm (khoá hàng), người chờ nhận token mới;
  - server trả 401 với token chưa hết hạn (bị thu hồi) → refresh một lần rồi thử lại;
  - refresh bị từ chối → **Needs sign-in**, báo người quản lý.
- **SDK che mất 401 của Streamable HTTP** (biến thành lỗi JSON-RPC chung): transport ghim nay ghi lại 401/403 nó thấy, nên lỗi vẫn được nhận là `auth`. Trước đó, khi đã biết transport, 401 hiện thành "not an MCP server".
- Server tổ chức: một lần đăng nhập chung do owner/admin làm (Q5); trang ghi "Signed in by X".
- Đổi URL hoặc đổi kiểu đăng nhập thì quên lần đăng nhập cũ.

**Đã làm — header và token lấy từ Secrets:**
- Giá trị `{{TÊN}}` (header, token, key, mật khẩu) được lấy từ Secrets **của phạm vi server** (server tổ chức dùng secret của tổ chức, server cá nhân dùng secret của chủ) mỗi lần gọi.
- Secret thiếu hoặc đang tắt thì dừng hẳn, không gửi giá trị rỗng: "The secret X is missing or turned off".
- API trả `secret_refs` (chỉ tên secret). Probe điền secret theo phạm vi server sẽ có.

**Đã làm — sức khoẻ** (`tools/mcp/health.py`):
- Trạng thái `needs_sign_in` / `error` / `not_checked` / `tools_changed` / `connected`; lưu `last_checked_at`, `last_ok_at`.
- Mỗi lần discover đều ghi lại kết quả.
- Lời gọi lúc chạy: server đang chạy tốt mà hỏng thì ghi ngay; đang hỏng sẵn thì ghi lại tối đa 5 phút một lần; gọi được lại thì xoá lỗi.
- Người quản lý được báo "X stopped working" / "Sign in to X again" mỗi trạng thái một lần, tối đa một lần mỗi ngày; chạy tốt lại thì lần hỏng sau lại được báo.
- Beat `check_mcp_servers`: mỗi giờ, có khoá phân tán, mỗi lượt tối đa 20 server; kiểm các server có agent dùng mà đã 6 giờ chưa kiểm (truy vấn dưới 1 ms nhờ GIN index `agents.tools`).
- Lỗi header (secret, đăng nhập) lúc nạp tool không làm hỏng run: tool trả lại lý do khi được gọi.

**Đã làm — frontend:**
- `SecretInput`: "From Secrets" (mặc định) hoặc "Type it", dùng cho token, key, mật khẩu, header.
- Kiểu đăng nhập "Sign in on its own page (OAuth)":
  - probe nhận ra server OAuth thì tự chọn kiểu này và hiện nút **Add and sign in**;
  - trang callback giải thích từ chối / state hết hạn;
  - tab Connection: "Signed in by X", Sign in again, Sign out;
  - Overview và thẻ trong danh sách có nút **Sign in** khi cần.

**Kiểm thử:**
- `tests/test_mcp_oauth_pg.py` (14 test, dùng authorization server của SDK trong bộ nhớ):
  - probe nói "oauth" hay "token";
  - từ đầu đến cuối (S256, resource, DCR, token mã hoá, tool chạy);
  - state dùng một lần, chỉ của người bắt đầu, hết hạn;
  - sai issuer, thiếu `iss` khi server có hỗ trợ;
  - refresh một lần cho 4 lời gọi đồng thời;
  - refresh bị từ chối → Needs sign-in, báo một lần, đăng nhập lại thì chạy;
  - token bị thu hồi → refresh;
  - đăng xuất / đổi URL / đổi kiểu đăng nhập thì quên đăng nhập;
  - thành viên không bắt đầu đăng nhập được;
  - metadata trỏ sang địa chỉ khác; scheme lạ;
  - tài liệu CIMD; xác thực client ở token endpoint;
  - lỗi 401 bị SDK che.
- `tests/test_mcp_health_pg.py` (9 test):
  - Secrets: lấy được giá trị; thiếu hoặc tắt; đúng phạm vi; probe;
  - báo một lần mỗi ngày; chạy tốt lại thì lần hỏng sau là tin mới;
  - debounce lúc chạy; lời gọi thành công xoá lỗi;
  - beat chỉ kiểm server có agent dùng và đã đến hạn.
- Toàn bộ backend: **1613 qua**.
- Đột biến **18/18** bị bắt (2 ca lúc đầu sống sót — metadata trỏ nơi khác, 401 bị che — đã thêm test).
- **E2E trên stack thật** (tài khoản demo):
  - **OAuth:** Check → tự chọn OAuth → Add and sign in → trang đăng nhập → callback (`code` bị xoá khỏi địa chỉ) → tab Tools → bật `whoami` → "Signed in by Demo User" → Test (2026-07-28) → Sign out → Needs sign-in (thẻ: "Sign in") → đăng nhập lại từ Overview → state bịa / bị từ chối đều được giải thích.
  - **Secrets:** tạo secret trong Settings → chọn "From Secrets" → Check → thêm, tool bật; trang ghi "from secret X", không lộ giá trị; tắt secret → Check now báo đúng tên.
  - Beat chạy thật trên dev.
- axe sạch (trừ toast của Nuxt UI, có từ trước).

**Chưa làm / cần bạn:**
- **Thử với một server OAuth công khai thật** (Linear, Notion, GitHub…): cần tài khoản → ghi ở pending.
- CIMD chỉ chạy khi `PUBLIC_API_URL` là https (bản production). Ở dev dùng DCR.
- Người quản lý có thể dùng secret của tổ chức trong header gửi tới URL họ chọn — ngang quyền với Custom Tools hiện nay (đã cân nhắc, chấp nhận).

### MC4 — xong (2026-10-24)

**Đã làm — "Đang dùng" và vòng đời** (`tools/mcp/usage.py`):
- **Agent "dùng" một server** khi `agents.tools` có tên một tool của server đó (bất kể tool đang ở trạng thái nào). Chỉ tính agent cùng phạm vi: server cá nhân → agent cá nhân của chủ; server tổ chức → agent của tổ chức.
- **`GET /{id}/usage`:**
  - tên agent: chỉ những agent người xem được dùng (`accessible_agents`); số còn lại hiện là "others";
  - mỗi tool: bao nhiêu agent dùng, số lần gọi, số lỗi, thời gian trung vị trong 30 ngày, lấy từ `runs.steps[].tool_calls` (index `idx_runs_agent`).
- **`used_by`** có trong danh sách (truy vấn con có tương quan, dùng GIN index của `agents.tools`) và ở trang server.
- **Xoá server đang có agent dùng (Q9):**
  - mặc định trả 409 `MCP_SERVER_IN_USE`, kèm số agent và tên các agent người xoá thấy được;
  - `?detach=true` gỡ tool của server khỏi agent, cả trong `approval_config`; mỗi thay đổi được giữ trong History của agent; người quản lý agent (trừ người xoá) được báo `mcp_tools_removed`;
  - ghi audit `mcp_server.deleted`; xoá cache tool.
- **Run ghi `missing_tools`** (cột mới, migration `mc4u5s6a7g8e`, nullable nên không viết lại bảng): tool agent có mà run không dùng được. Trang run có khung "This run went without N of its agent's tools", mỗi tool kèm lý do (`tool-status`).
- **Lỗi của tool MCP nay là `is_error`** trong bản ghi run và với model (`McpToolExecutor.execute`), nên số lỗi trong Usage là thật.

**Đã làm — gói và hạn mức theo phạm vi (đóng B2 cho MCP):**
- **Server tổ chức:** dùng gói và hạn mức của tổ chức, chỉ đếm server của tổ chức. Tổ chức Free không có server MCP, dù admin có gói nào.
- **Server cá nhân:** dùng gói của người đó, chỉ đếm server cá nhân.
- **Người Free là admin của một tổ chức Pro:** vẫn probe và thêm được server cho tổ chức.

**Đã làm — danh mục** (`tools/mcp/directory.yaml`, `GET /mcp-servers/directory`):
- Chỉ gồm server **chính mình đã nối thử ngày 2026-10-24** từ stack dev, với URL khớp trang tài liệu của hãng:
  - **nối được, đã liệt kê tool:** DeepWiki, Cloudflare Docs, Context7, Hugging Face;
  - **tìm được metadata OAuth và đăng ký client (CIMD hoặc DCR):** Linear, Notion, Sentry, Atlassian (`/v2/mcp` theo tài liệu hiện tại; `/v1` cũ), Stripe.
- **GitHub bị loại:** server không có CIMD hay DCR, cần một client đăng ký tay.
- **Trang thêm server:** tab "From the directory"; chọn một server thì điền URL và tên, kiểm ngay, chọn sẵn các tool gợi ý không có cờ cảnh báo; có link tới tài liệu của hãng.

**Đã làm — frontend:**
- Tab **Usage**: agent dùng server, hỏi trước tool nào; bảng số liệu từng tool.
- Dòng tool trong tab Tools có "Used by N agents · X calls in 30 days".
- Thẻ trong danh sách có "Used by N agents".
- **Hộp xoá:** nêu tên agent; nút "Remove its tools from N agents and delete". Nếu lúc đó có agent mới dùng server (409) thì tải lại và hỏi lại.
- Tab dạng pill đạt AA ở trạng thái không chọn.

**Kiểm thử:**
- `tests/test_mcp_usage_pg.py`: 8 test.
  - Usage: tên agent, hỏi trước, số lần gọi / lỗi / trung vị, mốc 30 ngày, agent của người khác không tính; `used_by` ở danh sách và trang server.
  - Thành viên chỉ thấy agent mình được dùng.
  - 409 rồi detach: tool và approval được gỡ; History; báo đúng người; server tắt.
  - Xoá server không ai dùng.
  - Gói và hạn mức theo phạm vi; danh mục.
  - Lỗi MCP là `is_error`; một run thật (fake LLM) ghi `missing_tools`, API trả về.
- Toàn bộ backend: **1621 qua**.
- Đột biến **12/12** bị bắt.
- **E2E trên stack thật** (tài khoản demo):
  - danh mục 9 server → **DeepWiki thật** (2025-11-25, 3 tool, chọn sẵn 3 tool) → thêm;
  - agent chọn `ask_wiki_question` → thẻ "Used by 1 agent" → tab Usage;
  - xoá: hộp nêu tên agent → "Remove its tools from 1 agent and delete" → agent không còn tool, History có bản cũ;
  - **chat thật (gemini)** trên agent có 6 tool chết → run thành công, `missing_tools` có 6 tên; trang run nêu từng tool kèm lý do.
- axe sạch; 390px không cuộn ngang.

**Còn lại / cần bạn:**
- Đăng nhập OAuth tới một server thật — cần tài khoản (PENDING_DECISIONS C5).
- B2 cho Custom Tools vẫn chờ.
- Khi số run lớn, có thể cần bảng thống kê theo ngày cho Usage. Hiện đọc thẳng từ `runs` trong 30 ngày; chưa đo trên dữ liệu lớn.
