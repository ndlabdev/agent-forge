# Custom Tools — kế hoạch cải tiến

> 2026-10-24. Custom Tool là một lời gọi HTTP do người dùng định nghĩa: URL, method, header, query, body có `{{tham_số}}` (model điền) và `{{SECRET}}` (lấy từ Secrets). Agent gọi nó như một tool.
> Kế hoạch đi theo cách đã làm ở MCP Servers (docs/MCP_SERVERS_PLAN.md) và Prompt Library để giao diện và hành vi đồng bộ.

## 1. Lỗi đã kiểm chứng (chạy thật, không chỉ đọc code)

| # | Lỗi | Bằng chứng | Mức |
|---|---|---|---|
| C1 | **Lộ thông tin đăng nhập khi chuyển hướng:** server trả 302 sang origin khác thì request sau vẫn mang `Authorization` (và mọi header chứa secret) | Server thử ở cổng khác nhận được `Bearer SECRET-TOKEN` | Nghiêm trọng |
| C2 | **Model điền được host:** `{{tham_số}}` được phép nằm trong phần host của URL → một prompt injection có thể đổi đích và nhận header chứa secret | Đọc code + C1 (không có kiểm nào) | Nghiêm trọng |
| C3 | **Secret lọt vào kết quả trả cho model:** dòng đầu kết quả là URL đầy đủ; secret đặt trong URL (hoặc server phản hồi lại nó) đi vào ngữ cảnh model và bản ghi run | Kết quả: `200 OK http://…/echo?id=&key=` | Cao |
| C4 | **Thiếu tham số bắt buộc thì gửi giá trị rỗng**, không báo lỗi | Request đi với `id=` dù `id` là required | Cao |
| C5 | **Secret không tìm được thì thay bằng chuỗi rỗng** (chỉ secret đang tắt mới bị chặn) | Request đi với `key=` | Cao |
| C6 | **Nút Test luôn hiện status 0:** endpoint tìm dòng `Status: …` mà bộ định dạng không bao giờ viết | `any(line.startswith("Status: "))` → False | Trung bình |
| C7 | **Test không dùng được secret:** tool chạy thử không có ngữ cảnh người dùng nên `{{SECRET}}` thành rỗng (C5) | Đọc code: `_user_id` là None | Cao |
| C8 | **Kiểu dữ liệu bị đổi thành chuỗi:** `{"n": "{{n}}"}` với n = 5 gửi `"5"` | Body nhận `{"n":"5"}` | Trung bình |
| C9 | **Trùng tên trong tổ chức:** tên chỉ duy nhất theo người tạo (`uq_custom_tools_user_name`). Hai admin tạo cùng một tên thì agent tổ chức nạp hai tool cùng tên → nhà cung cấp LLM từ chối run. Ngược lại, một người không thể có tool cá nhân trùng tên với tool tổ chức của mình | Đọc code tạo + registry | Cao |
| C10 | **Tên bắt đầu bằng `mcp_` không bao giờ chạy** (registry chuyển tên đó sang MCP) | Đọc code registry | Thấp |
| C11 | **Không giới hạn kích thước** body template, input schema, test payload, giá trị header | Schema chỉ giới hạn URL và mô tả | Trung bình |
| C12 | **Gói và hạn mức tính theo người tạo,** không theo tổ chức (PENDING_DECISIONS B2) | Đọc code | Trung bình |
| C13 | **Xoá tool đang có agent dùng:** agent giữ tên chết, không ai được báo; xoá xong mới biết | Đọc code (sau MC4 thì run ghi `missing_tools`) | Trung bình |
| C14 | **Tool ghi / xoá dữ liệu chạy mà không hỏi:** POST/PUT/DELETE không có nhãn "Acts outside", không mặc định hỏi trước (khác với MCP) | `acts_outside=False` cho custom tool | Trung bình |
| C15 | **Thành viên (không quản lý) chạy thử được tool của tổ chức** — sau khi sửa C7, việc này cho phép đọc phản hồi có thể chứa secret | Test chỉ kiểm quyền xem | Trung bình |
| C16 | **Placeholder không phải tham số cũng không phải secret** thì lặng lẽ thành rỗng | Đọc code | Trung bình |
| C17 | Không ghi audit khi đổi hoặc xoá tool của tổ chức (đổi URL ảnh hưởng mọi agent của tổ chức) | Đọc code | Thấp |

**Giao diện** (rà theo chuẩn đã dùng ở MCP và Prompt Library):
- header, body, query là ô JSON thô;
- không thử được trước khi lưu;
- tab là nút, không phải tablist;
- không biết tool nào đang được agent nào dùng;
- không có nhãn rủi ro;
- không có trạng thái lỗi kèm "Try again";
- chữ 11px;
- thẻ không có hành động tiếp theo.

## 2. Quyết định (theo đề xuất, như MCP Q1–Q9)

| # | Câu hỏi | Chọn |
|---|---|---|
| Q1 | Host trong URL phải là chữ cố định (tham số chỉ được ở path và query)? | Có |
| Q2 | Tool POST/PUT/PATCH/DELETE mặc định **hỏi trước khi chạy** khi thêm vào agent (GET thì không)? | Có |
| Q3 | Chỉ người quản lý tool mới được chạy Test? | Có |
| Q4 | Placeholder không phải tham số cũng không phải secret của phạm vi → từ chối khi lưu? | Có (thông báo nói rõ phải tạo secret trước) |
| Q5 | Gói và hạn mức theo phạm vi (đóng B2 cho Custom Tools)? | Có |
| Q6 | Xoá tool đang dùng: 409 + "gỡ khỏi agent rồi xoá" (như MCP)? | Có |
| Q7 | Nhập từ lệnh cURL? OpenAPI để sau | cURL: có |

## 3. Giai đoạn

### CT0 — Đúng và an toàn (backend)
- **Chuyển hướng:**
  - sang origin khác: bỏ `Authorization`, header xác thực và mọi header chứa giá trị secret; không mang body;
  - 307/308 cùng origin: giữ method và body.
- **Host cố định (Q1):** kiểm khi lưu, và kiểm lại lúc chạy.
- **Đối số:**
  - kiểm theo input schema (jsonschema) trước khi gọi; thiếu hoặc sai kiểu thì trả lỗi rõ ràng cho model;
  - giá trị đúng bằng `{{p}}` giữ nguyên kiểu (số, boolean, object).
- **Secret:**
  - secret không có hoặc đang tắt → dừng hẳn (không gửi giá trị rỗng);
  - secret dùng được cả trong cấu hình xác thực;
  - mọi giá trị secret và thông tin đăng nhập bị **che** trong kết quả trả cho model (URL, header, body).
- **Kết quả có cấu trúc** (status, header, body, thời gian) dùng chung cho run và Test; sửa C6.
- **Test (Q3):** chỉ người quản lý; chạy trong phạm vi của tool, nên dùng được secret.
- **Lưu (Q4):** từ chối placeholder không rõ nguồn; giới hạn kích thước; schema phải là JSON Schema hợp lệ.
- **Tên:**
  - duy nhất theo phạm vi (partial index giống MCP);
  - chặn tiền tố `mcp_` và tên tool có sẵn.
- **Gói và hạn mức theo phạm vi (Q5).**
- **Audit** khi tạo, sửa, xoá.

### CT1 — Trong agent và vòng đời
- Rủi ro theo method: GET = Read-only, POST/PUT/PATCH = Can change data, DELETE = Can delete.
- Mọi custom tool đều "Acts outside".
- Cột `ask_before` (mặc định theo Q2); thêm tool vào agent thì đưa vào `approval_config`.
- `GET /{id}/usage`: agent dùng tool, số lần gọi, lỗi, thời gian trung vị (giống MCP).
- `used_by` ở danh sách.
- Xoá khi đang dùng → 409 / `?detach=true` (Q6).
- Trang run nói lý do khi thiếu custom tool.

### CT2 — Giao diện mới (đồng bộ MCP / Prompt Library)
- **Danh sách:** giới thiệu ngắn, tìm kiếm, lọc All / Mine / Tổ chức, thẻ (method, host, rủi ro, Used by), các trạng thái.
- **Trình soạn tool** (tạo và sửa):
  - **Cơ bản:** tên hiển thị → tên máy tự sinh;
  - **Request:** method, URL với placeholder được tô màu, bảng tham số (kiểu, bắt buộc, mô tả, danh sách giá trị), query và header theo từng dòng, body JSON, giá trị lấy từ Secrets;
  - **Xác thực;**
  - **Kiểm tra trực tiếp:** placeholder lạ, host có tham số, secret thiếu, rủi ro;
  - **Thử trước khi lưu**, có xem trước request đã che secret;
  - **Nhập từ cURL (Q7).**
- **Trang tool:** tab Overview / Test / Usage / Settings (`UTabs`, hash trong URL).
- **Hộp chọn tool:** "Acts outside", rủi ro, "Asks before running".
- axe sạch; 390px không cuộn ngang.

### Để sau
- Nhập từ OpenAPI.
- Lịch sử phiên bản của tool.
- Phản hồi dạng stream.

## 4. Kiểm thử mỗi giai đoạn
- Test Postgres với server HTTP thật trên cổng cục bộ.
- Đột biến (khôi phục từ bản sao).
- Toàn bộ backend.
- E2E trình duyệt trên tài khoản demo (tự thao tác trên UI), axe, 390px.
- Rà soát an toàn, bảo mật, hiệu năng, rồi commit.

## 5. Tiến độ

### CT0 — xong (2026-10-24)

**Đã sửa C1–C12, C15–C17:**
- **Bộ thực thi viết lại** (`tools/custom_tool_executor.py`, `tools/custom_templates.py`):
  - một lời gọi có cấu trúc (`call` → `HttpResult`) dùng chung cho run và nút Test;
  - kiểm đối số bằng jsonschema (được ghim trong `requirements.txt`);
  - giữ kiểu dữ liệu cho giá trị chỉ gồm `{{p}}`; tham số tuỳ chọn bị bỏ trống thì bỏ luôn mục query / header / khoá body tương ứng;
  - secret thiếu hoặc đang tắt → dừng; secret dùng được trong cấu hình xác thực;
  - che mọi giá trị secret và thông tin đăng nhập (cả dạng URL-encode) trước khi cắt kết quả;
  - chuyển hướng sang origin khác: bỏ `Authorization` / `Cookie` / header xác thực / header chứa secret, đổi sang GET, không mang body; 307/308 cùng origin giữ method và body;
  - phản hồi 4xx/5xx là `is_error`.
- **Khi lưu:**
  - host cố định; không có thông tin đăng nhập trong URL;
  - placeholder phải là tham số hoặc secret đang bật của phạm vi (422 `PLACEHOLDER_UNKNOWN` kèm tên);
  - giới hạn: 30 header, 30 query, giá trị header 4.000 ký tự, query 2.000 ký tự, body 32 KB, schema 32 KB / 50 tham số, test payload 16 KB;
  - schema phải là JSON Schema hợp lệ, `required` nằm trong `properties`, tên tham số hợp lệ;
  - header của kết nối bị chặn.
- **Tên:**
  - duy nhất theo phạm vi, tính trên tool còn dùng (migration `ct0n1a2m3e4s`: partial index cá nhân / tổ chức; tên trùng sẵn có trong một tổ chức được đổi thành `_2`, `_3`… cả trong agent — dev không có trường hợp nào);
  - chặn tiền tố `mcp_` và tên tool có sẵn; tên của tool đã xoá dùng lại được.
- **Gói và hạn mức theo phạm vi** (đóng B2 cho Custom Tools).
- **Test:** chỉ người quản lý (403 cho thành viên); chạy trong phạm vi của tool (dùng được secret); trả status, header, body (đã che, cắt ở 100.000 ký tự), thời gian, và request đã gửi (đã che).
- **Audit:** `custom_tool.created`, `custom_tool.updated` (kèm tên các trường đổi, không có giá trị), `custom_tool.deleted`.

**Kiểm thử:**
- `tests/test_custom_tools_ct0_pg.py`: 26 test, với server HTTP thật trên cổng cục bộ.
- Hai test cũ được cập nhật theo tên hàm mới (`_secrets`, `_auth_headers`), giữ nguyên ý: phạm vi secret; giải mã một lần.
- Toàn bộ backend: **1647 qua**.
- Đột biến **22/22** bị bắt (sống sót: phạm vi secret — đã có `test_org_scope_pg` bắt; một đột biến audit viết sai cú pháp — viết lại thì bị bắt).
- **E2E trên giao diện hiện tại** (tài khoản demo): placeholder lạ → thông báo rõ; lưu được; Test hiện **200** (trước đây luôn 0).

### CT1 — xong (2026-10-24)

**Đã làm (sửa C13, C14):**
- **Rủi ro theo method** (`custom_templates.risk`): GET = Read-only, POST/PUT/PATCH = Can change data, DELETE = Can delete. Mọi custom tool trong hộp chọn của agent đều "Acts outside". `ToolOut.risk` dùng chung cho custom và MCP.
- **`ask_before`** (migration `ct1a2s3k4b5f`; tool cũ: bật nếu không phải GET):
  - thêm tool có `ask_before` vào agent thì tool vào `approval_config` (Q2);
  - tool được tìm theo **phạm vi của agent** (một tool cá nhân và một tool tổ chức trùng tên thì mỗi agent theo tool của phạm vi mình);
  - tắt "hỏi trước" thì ghi audit `custom_tool.runs_without_asking`.
- **`GET /custom-tools/{id}/usage`:** agent dùng tool (chỉ nêu tên agent người xem được dùng, còn lại là "others"); số lần gọi, lỗi, trung vị trong 30 ngày. `used_by` có ở danh sách và trang tool.
- **Xoá khi đang dùng (Q6):** 409 `CUSTOM_TOOL_IN_USE` kèm tên agent; `?detach=true` gỡ tool khỏi agent và khỏi `approval_config`, lưu History, báo người quản lý agent; ghi audit kèm số agent bị gỡ.
- **`GET /tools/status`** (chung cho MCP và custom): vì sao một tool của agent không chạy — custom tool: `deleted` / `unknown` / `ok`; MCP: theo server. Chip trong agent và khung trên trang run dùng nó; bỏ query cũ chỉ dành cho MCP ở frontend.
- **Dùng chung với MCP:** `tools/usage.py` (thống kê từ runs, gỡ khỏi agent); `core/json_ops.array_has` (Postgres `?` dùng GIN index, đã xem EXPLAIN; SQLite `json_each` cho các test cũ).

**Kiểm thử:**
- `tests/test_custom_tools_ct1_pg.py`: 7 test.
- Toàn bộ backend: **1654 qua**. Bốn test SQLite cũ lỗi vì toán tử JSONB; đã sửa bằng `array_has`, không đổi test.
- Đột biến **11/11** bị bắt (một ca lúc đầu sống sót — thành viên xem Usage — đã thêm test).
- **E2E trên giao diện hiện tại** (tài khoản demo):
  - tạo tool POST → `ask_before` bật;
  - hộp chọn: "Acts outside · Can change data · Asks before running (set on the tool)", axe sạch;
  - lưu agent → tool vào approval;
  - xoá khi agent đang dùng → "1 agent uses this tool…", tool vẫn còn;
  - tool bị xoá trước đây → chip "Unavailable: This custom tool was deleted".

### CT2 — xong (2026-10-24)

**Đã làm — backend:**
- `POST /custom-tools/try`: thử một tool đang viết mà không lưu gì.
  - Kiểm như khi lưu: host, placeholder, kích thước, schema.
  - Chạy trong phạm vi tool sẽ có, nên dùng được secret của phạm vi đó.
  - Đang sửa một tool đã lưu (`tool_id`, phải là người quản lý): dùng lại thông tin đăng nhập đã lưu nếu không nhập mới.
  - Bản nháp của tổ chức: chỉ owner/admin.
  - Giới hạn 10 lần/phút.
- Nút Test và Try dùng chung `_run_test`.

**Đã làm — giao diện** (đồng bộ MCP Servers / Prompt Library: `.primary-aa`, `UTabs` có hash, các trạng thái rỗng / lỗi / đang tải):
- **Danh sách:**
  - giới thiệu ngắn; tìm kiếm; lọc theo method và All / Mine / Tổ chức;
  - thẻ: rủi ro, `METHOD host`, mô tả, của ai, "asks before running", "Used by N agents", "changed …";
  - bỏ nút xoá trên thẻ (chuyển vào Settings).
- **Trình soạn** (`CustomToolEditor`, dùng cho tạo và sửa):
  - **Start from a cURL command** (`parseCurl`: `-X`, `-H`, `-d` / `--data*` / `--json`, `-u`, `-G`, `-A`, `--url`, có nháy và xuống dòng; Bearer → Sign-in, Basic → Sign-in);
  - **Cơ bản:** tên hiển thị → tên máy tự sinh (`slugify`); mô tả là thứ model đọc;
  - **Request:** method + URL; query và header theo từng dòng (`KeyValueRows`, có menu chèn `{{tham_số}}` / `{{SECRET}}`); body JSON (ẩn với GET), báo lỗi JSON ngay;
  - **Tham số** (`ParamRows`): tên, kiểu (Text / Number / Whole number / Yes-no), bắt buộc, mô tả, giá trị cho phép (enum);
  - **Sign-in** dùng chung `AuthFields` của MCP (không có OAuth), token / key / mật khẩu lấy từ Secrets hoặc nhập trực tiếp;
  - **Hành vi:** thời gian chờ; "Ask before running" (mặc định theo method cho tới khi người dùng tự chọn); của ai (cá nhân / tổ chức);
  - **Checks bên phải:** host cố định; placeholder không phải tham số cũng không phải secret (kèm nút **Add as parameters**); tên tham số trùng; body hợp lệ; tham số không dùng; mô tả đủ rõ; rủi ro và "Acts outside";
  - **Try it:** form sinh từ tham số → request thật → kết quả (status, thời gian, request đã gửi, header, body; đã che secret);
  - hỏi trước khi rời trang khi chưa lưu.
- **Trang tool** (tab Overview / Edit / Test / Usage / Settings; Edit và Test chỉ cho người quản lý, thành viên mở `#edit` thì về Overview):
  - **Overview:** mô tả, request, hỏi trước, đăng nhập, Used by, bảng tham số (dùng lại `ToolParams` của MCP);
  - **Usage:** số lần gọi / lỗi / thời gian điển hình 30 ngày; danh sách agent (hỏi trước hay không);
  - **Settings:** xoá — hộp nêu tên agent, "Remove it from N agents and delete"; nếu lúc đó có agent mới dùng (409) thì tải lại và hỏi lại.
- Bỏ `Form.vue`, `SecretPicker.vue`, `TestPanel.vue`, `TestResult.vue`, `validations/custom-tool.ts`.

**Kiểm thử:**
- `/try`: 3 test.
- `utils/customTool.ts`: 28 kiểm tra (bun): cURL, tên, host, chuyển đổi schema ↔ tham số, checks.
- Toàn bộ backend: **1657 qua**.
- Đột biến `/try` **5/5** bị bắt (một ca lúc đầu sống sót — phạm vi secret của bản nháp tổ chức — đã thêm test).
- **E2E trình duyệt** (tài khoản demo, server echo cục bộ):
  - danh sách → New tool → dán cURL → Fill in (method, URL, query, body, token);
  - tên máy tự sinh;
  - body có `{{title}}` / `{{count}}` → Checks báo → **Add as parameters** → `count` đổi thành Whole number;
  - **Try it**: 200, token hiện `Bearer •••`, `count` gửi là số 3;
  - Add tool → Overview → Edit + Save → Test 200;
  - agent chọn tool → được hỏi trước → Usage hiện agent;
  - Delete: hộp nêu tên agent → gỡ và xoá; agent không còn tool.
- axe sạch ở mọi màn hình. Một lỗi `aria-hidden-focus` chỉ xuất hiện khi dropdown đang đóng; kiểm lại sau khi ổn định thì sạch.
- 390px: danh sách, tạo mới, Overview, Edit đều không cuộn ngang.

**Để sau:** nhập từ OpenAPI; lịch sử phiên bản của tool.
