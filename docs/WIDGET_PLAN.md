# Widget — phân tích và kế hoạch nâng cấp

> Created: 2026-10-15 · **Bản 2: rà lại từng nhận định** (bản 1 viết nhanh, có chỗ sai hoặc nói quá, xem §2).
> Trạng thái: **ĐÃ LÀM** (2026-10-16, chưa push) — G0 `ecc7139` · G0.1 `2c1aae2` · G1 `942ab0e` · G2 `df680f0` · C1 `7f4b9fc` · G3 (tài liệu). Tài liệu: [`features/widget.md`](features/widget.md) · test case: [`features/widget-test-cases.md`](features/widget-test-cases.md).
>
> **Khác với bản đề xuất này:**
> - **Token khách** do trình duyệt tự sinh, server chỉ lưu SHA-256 ở tin nhắn đầu tiên. Không cần `POST /session`, và khách chỉ xem trang thì không phát sinh ghi DB.
> - **Xem trước** trong tab là một cuộc trò chuyện thật, được tính như của khách. Không có "chế độ thử" được miễn trần, vì đó sẽ là lối vòng qua các giới hạn.
> - **👍/👎 của khách (C1)** lưu riêng ở `runs.visitor_rating`, không có ghi chú, và Auto-Optimize không đọc. Nhận định trước đó rằng có thể ghi thẳng vào `Run.rating` là sai: đó là thứ Auto-Optimize học, kèm cả ghi chú.
> - **Làm thêm, ngoài bản này:**
>   - G0.1: luồng trả lời có thể treo; WS chuyển cả sự kiện của tool cho khách; cache Redis cho cấu hình công khai; iframe chỉ tải khi mở; bộ dọn run treo gửi `done`.
>   - C2: câu hỏi gợi ý. C3: ngôn ngữ. Nguồn trích dẫn (bật theo ý chủ).
> - **Để sau:** C4 (agent nhớ khách cũ), C5 (biểu đồ), C6 (Turnstile), C7 (thu email khách, chuyển cho người thật).
>
> Cách làm:
> - Đọc toàn bộ đường đi: `api/v1/widgets.py`, `models/agent_widget.py`, `schemas/widget.py`, `static/widget-embed.js`, `static/widget-embed.html`, `core/http_middleware.py` (header / CORS), `core/rate_limit.py` (IP thật), `tools/dry_run.py`, các sự kiện engine phát ra kênh `run:{id}`, `api/v1/chat.py` + `interop/common.py` (hạ tầng chat dùng lại được), và tab Widget ở frontend.
> - Chạy thật trên trang nhúng bằng trình duyệt, với agent thử **Widget · Probe** (tài khoản chính, model Gemini).
>
> Ký hiệu bằng chứng: **[thử]** đã tái hiện · **[code]** đọc code, chưa chạy · **[dữ liệu]** DB dev.

## 1. Kết luận

**Nên giữ và nâng cấp, không bỏ.** Widget là cách duy nhất để agent nói chuyện với **khách truy cập website** của người dùng, và đã được ghi trong gói Pro. Trigger URL dành cho máy, MCP / A2A dành cho lập trình viên, không thay được nó.

Nhưng hiện widget **chưa thực sự là chat**, và **rào chắn cho công chúng đặt sai chỗ**:

1. **Không nhớ hội thoại** [thử]: mỗi tin nhắn là một run riêng lẻ.
2. **Danh sách domain cho phép không bảo vệ được gì** [thử]: nó chặn chính widget thật, trong khi cho lọt request tự khai `Origin`. Bên cạnh đó, trang nhúng cho phép **mọi** site nhúng (`frame-ancestors *`), và API chat trả CORS cho **mọi** `Origin`.
3. **Khách lạ dùng được mọi tool của agent**, kể cả tool có tác dụng phụ [code].
4. **Không có trần chi phí theo ngày** [code]. Kẻ tấn công rút được credit và **chiếm hết số run chạy đồng thời của chủ**, làm run của chính chủ, Schedule và Webhook bị chặn.
5. **Giới hạn "10 tin / phút / IP" dùng sai IP trên production** [code]: sau Caddy, mọi khách có chung một IP.

## 2. Những gì bản 1 nói sai hoặc nói quá (đã sửa trong bản này)

| Bản 1 nói | Thực tế khi rà lại |
|---|---|
| WebSocket rò dữ liệu là 🔴 | Đúng là lỗi, đã tái hiện. Nhưng muốn khai thác **phải biết id của run** (UUID ngẫu nhiên), mà khách chỉ thấy id của run của chính mình. Hạ xuống 🟠 (phòng thủ nhiều lớp). |
| "Botnet tiêu tới ~170.000 run mỗi ngày" | Đó chỉ là trần lý thuyết của giới hạn tần suất. Thực tế bị chặn bởi **số run đồng thời** (Pro: 10) và **số dư credit**. Rủi ro đúng là: credit bị rút cạn, và **chủ bị chiếm hết 10 suất chạy đồng thời** trong lúc bị tấn công. |
| "Chủ agent không xem được khách đã hỏi gì" | Sai một phần: mỗi tin nhắn **là một run trong danh sách Runs** (có nhãn "via widget"). Cái thiếu là không gom theo cuộc trò chuyện và không biết khách nào. |
| Chặn tool của khách bằng cơ chế "chạy giả" (`dry_run`) | **Không dùng được**: tool chạy giả trả *"Assume it succeeded"*, nên agent sẽ nói với khách "đã gửi email" trong khi không gửi gì. Phải **gỡ hẳn** tool khỏi run. |
| "Dùng lại `start_turn` như MCP / A2A" | Không dùng nguyên được: `start_turn` áp `rl:run:{chủ}` 10 lượt / phút cho **mọi** khách của chủ. Widget phải gọi thẳng `_send_message_core`, có giới hạn riêng. |
| Trần chi phí "Redis `INCR`" | Redis cache có thể xoá khoá (allkeys-lru), đúng lỗi vừa sửa ở idempotency. Trần phải đếm trong **DB**. |
| (bỏ sót) | Sai IP sau proxy (S7), CORS trả về mọi `Origin` (S8), `frame-ancestors *` (S4), "conversations" thực ra đếm tin nhắn (U4). |
| (đã kiểm, **không phải lỗi**) | WebSocket **không** gửi đầu vào / đầu ra của tool: `tool_call` / `tool_result` chỉ có tên tool và cờ thành công. Ngoại lệ duy nhất là `approval_needed`, có kèm đầu vào tool (xem S6). Câu trả lời hiển thị bằng `textContent`, nên không có XSS. |

## 3. Hiện tại

### 3.1 Luồng

```
Tab Widget ─► POST /agents/{id}/widget  (gói trả phí theo NGƯỜI, không theo tổ chức)
               → agent_widgets: widget_key (công khai), allowed_domains, config
Website khách: <script src=".../widget/embed.js" data-widget-key="…">
  embed.js (chạy trên site khách) → nút tròn + iframe .../widget/embed/{key}  (trang trên domain AgentForge)
           GET /widget/{key}/config (CORS) → đổi màu nút
  iframe:  GET  /widget/{key}/config → tiêu đề, màu, lời chào
           POST /widget/{key}/chat {"message"}       Origin = domain AgentForge (không phải site khách)
              10 / phút / (key, request.client.host) · 120 / phút / chủ
              so Origin với allowed_domains · credit + gói CÁ NHÂN · số run đồng thời của chủ
              → Run(task = đúng tin này, origin="widget") → run_agent_task (đầy đủ tool, có thể chờ phê duyệt)
           WS   /widget/{key}/ws/{run_id}           kiểm: run.user_id == chủ widget
              → mọi sự kiện của run: text_delta, tool_call(tên), …, done(result)
Header: trang nhúng `frame-ancestors *`; API /widget/* trả Access-Control-Allow-Origin = Origin gửi lên
```

### 3.2 Làm tốt — giữ lại

- Câu trả lời hiển thị bằng `textContent`: không XSS. [code]
- Chỉ trả cấu hình công khai (tên agent, màu, lời chào). [code]
- Có giới hạn tần suất theo chủ (120 / phút) và khoá advisory khi đếm số run đồng thời. [code]
- Sự kiện tool chỉ mang tên tool. [code]
- Stream câu trả lời có thời hạn. [code]

### 3.3 Dữ liệu dev [dữ liệu]

2 widget, tổng 7 tin nhắn (cột `total_conversations`), không widget nào đặt domain. Một widget gắn với agent có tool `file_create`.

## 4. Vấn đề, từng mục

Ký hiệu mức: 🔴 rủi ro thật · 🟠 sai hoặc thiếu chức năng cốt lõi · 🟡 thiếu.

### S1 🔴 — Khách lạ dùng được tool có tác dụng phụ [code]

- **Chứng cứ:** run của widget đi qua `_execute_inner` → `engine.run` với đúng `agent.tools`, `dry_run_tools=False`. Không có lọc tool theo nguồn.
- **Hệ quả:** nếu chủ đã cấp cho agent `email_send`, `http_request`, `slack_notify`, `google_sheets`, `github`, custom tool hay MCP, thì một khách bất kỳ có thể khiến agent gửi email, gọi API, ghi dữ liệu nhân danh chủ, kể cả bằng prompt injection.
- **Phạm vi:** chỉ ảnh hưởng agent có tool hành động. Agent chỉ có tool đọc thì không.

### S2 🟠 — WebSocket công khai đọc được run không thuộc widget [thử]

- **Chứng cứ:** truy vấn chỉ kiểm `AgentWidget.user_id == Run.user_id`. Thử thật: dùng key của **Widget · Probe** mở WS với id của một run tạo trong app thuộc agent khác → nhận được `done` kèm câu trả lời.
- **Điều kiện khai thác:** phải biết id của run. Id là UUID ngẫu nhiên, khách chỉ nhận id của run của mình. Run id có thể lộ qua payload webhook, ảnh chụp, log.

### S3 🔴 — Không có trần chi phí theo ngày; chủ có thể bị chiếm hết suất chạy [code]

- **Chứng cứ:** chỉ có 10 / phút / (key, IP) và 120 / phút / chủ. Run của widget dùng chung bộ đếm số run đồng thời với mọi run của chủ (`RunStatus.COUNTED`; Pro: 10).
- **Hệ quả:**
  1. credit bị tiêu tới 0 (khi đó chat trả 402);
  2. trong lúc bị tấn công, **10 suất chạy của chủ bị chiếm**, nên run tạo từ app trả 429, và Schedule / Webhook bị bỏ qua (`concurrency`).

### S4 🟠 — Domain cho phép đặt sai chỗ [thử]

- **Chứng cứ (thử):** đặt `allowed_domains = ["example.com"]`, mở trang nhúng, gửi tin → *"This domain is not authorized"*, vì request đi ra từ iframe nên `Origin` = domain AgentForge. Gửi thẳng kèm `Origin: https://example.com` → **201**.
- **Chứng cứ (code):** trang nhúng luôn trả `Content-Security-Policy: frame-ancestors *`, nên bất kỳ site nào cũng nhúng được, bất kể cấu hình.
- **Hệ quả:** tính năng hiện chỉ có hai trạng thái, hoặc **hỏng** (đặt domain) hoặc **không chặn gì** (để trống).

### S5 🟠 — Tiền, gói và quyền không đi qua đường chung [code]

- `select_model(user.tier, …)`, `user.credits < credit_cost`: tính theo **cá nhân**, kể cả agent của tổ chức (run thật trừ quỹ tổ chức).
- Không kiểm gói khi chat: hạ xuống Free vẫn chạy.
- Không kiểm `can_use_agent`: thành viên đã rời tổ chức vẫn chạy được widget trên agent của tổ chức; `stop_for_org_exit` chưa tắt widget.
- Tự viết lại phần kiểm thay vì dùng `_preflight_and_create_run` như Webhook giờ đã dùng.

### S6 🟠 — Agent có phê duyệt làm treo widget [code]

- Run của widget được phép tạm dừng chờ duyệt (`allow_suspend=True`). Khách thấy "đang gõ…" tới khi WS hết hạn (`TIMEOUT_SECONDS + 30`).
- Mỗi agent chỉ có tối đa **10** run đang chờ (`MAX_WAITING_PER_AGENT`): 10 khách gặp tool cần duyệt là widget không chạy nữa (`TOO_MANY_WAITING`).
- Sự kiện `approval_needed` có kèm đầu vào tool, gửi xuống trình duyệt khách.

### S7 🟠 — Giới hạn theo IP dùng sai IP sau proxy [code]

- `widget_chat` dùng `request.client.host`. Hệ thống đã có `_get_client_ip` (đọc `X-Forwarded-For` qua `TRUSTED_PROXIES`), nhưng widget không dùng.
- Production chạy sau Caddy (`infra/Caddyfile`), nên mọi khách có chung IP của Caddy: **10 tin / phút cho toàn bộ khách của một widget**. Khách thật bị chặn khi có hơn 10 tin / phút, và log ghi sai IP.

### S8 🟠 — API chat nhận request từ mọi website [code]

- Middleware trả `Access-Control-Allow-Origin: <Origin gửi lên>` cho mọi `/api/v1/widget/*`. Khi `allowed_domains` trống (mặc định), **trang của bất kỳ ai** cũng gọi được API chat bằng key của bạn, ngay từ trình duyệt của người xem trang đó.
- Chỉ `GET /config` cần CORS (do `embed.js` chạy trên site khách). Chat và WS chỉ nên nhận request từ chính trang nhúng.
- Lưu ý: script ngoài trình duyệt (curl) luôn gọi được, vì widget key là công khai. **Rào chắn tiền thật sự là trần chi phí (S3)**, phần domain chỉ chặn được trình duyệt.

### C1 🟠 — Không nhớ hội thoại [thử]

Trên trang nhúng: "My name is Lan and my favourite colour is teal." → "What is my name and favourite colour?" → *"I don't know your name or your favorite color since you haven't told me yet."*. Run có `task` = đúng tin nhắn, không có lịch sử.

### C2 🟠 — Tải lại trang là mất hội thoại [code]

Tin nhắn chỉ nằm trong DOM của iframe.

### C3 🟡 — Chủ agent không xem được theo cuộc trò chuyện [code]

Mỗi tin là một run "via widget" trong danh sách Runs, nhưng không gom theo cuộc trò chuyện, không biết các tin nào của cùng một khách.

### C4 🟡 — Markdown hiển thị thô [code]

`**đậm**`, danh sách, link hiện nguyên ký tự.

### U1 🟠 — `position` và `logo_url` không có tác dụng [code]

Form có hai ô này, nhưng:
- `embed.js` lấy vị trí từ thuộc tính `data-position`, mà mã nhúng do tab Widget sinh ra không có thuộc tính đó, và không đọc `config.position`;
- trang nhúng không dùng `logo_url`.

### U2 🟡 — Không có bản xem trước trong tab Widget [code]

### U3 🟡 — Link "Powered by AgentForge" trỏ tới `#` [code]

### U4 🟡 — "conversations" thực ra là số tin nhắn [code]

`total_conversations` được cộng thêm 1 ở **mỗi** request chat; bảng thống kê ghi "N conversations".

## 5. Thiết kế

### 5.1 Hội thoại của khách (C1–C3)

- **Bảng mới `widget_visitors`:** `widget_id`, `token_hash` (SHA-256 của token ngẫu nhiên do server cấp), `chat_session_id`, `created_at`, `last_seen_at`, `messages_today`, `day`.
- **Lấy token:** trang nhúng gọi `POST /widget/{key}/session` để nhận token, rồi lưu trong `localStorage` trên domain trang nhúng.
- **Cuộc trò chuyện:** mỗi khách có một `ChatSession(origin="widget")` thuộc chủ widget. Sidebar chat đã ẩn mọi session có `origin`.
- **Gửi tin:** gọi thẳng `_send_message_core(session, …, origin="widget")`. Phần này có sẵn lịch sử hội thoại, stream qua `run_chat_message_task`, nguồn trích dẫn, và đi qua `_preflight_and_create_run`, nên xử lý luôn S5 về tiền và gói.
- **Giới hạn hội thoại:** tối đa 50 lượt; im lặng 24 giờ thì bắt đầu cuộc trò chuyện mới.
- **Tải lại trang:** `GET /widget/{key}/conversation` (kèm token) trả các tin gần nhất.
- **Phía chủ:** tab Widget có danh sách **Cuộc trò chuyện**, xem được transcript và xoá. Khách thấy một dòng thông báo "Cuộc trò chuyện có thể được chủ website xem lại".

### 5.2 Khách lạ được dùng tool nào (S1, S6)

- Run của khách chỉ có **tool đọc**: dùng danh sách cho phép `READ_ONLY_TOOLS` của `dry_run.py`. Các tool khác bị **gỡ khỏi run**, không phải chạy giả, để agent không bao giờ nói "đã làm" điều nó không làm.
- **Đưa vào quyết định (§8):** `code_execute` có nằm trong nhóm cho khách hay không. Nó an toàn về dữ liệu nhờ sandbox, nhưng tốn tài nguyên máy chủ.
- Chủ có thể **bật từng tool hành động** cho widget (`config.visitor_tools`), kèm cảnh báo rõ ràng.
- Run của khách **không bao giờ tạm dừng chờ duyệt**: tool cần duyệt không được đưa cho khách, và agent nhiều bước có bước phê duyệt thì bị từ chối cho widget, giống cách Eval đang làm.

### 5.3 Chặn đúng chỗ (S2, S4, S8)

- **Trang nhúng:** `frame-ancestors` lấy từ `allowed_domains` của **chính widget đó** (kèm subdomain); để trống thì giữ `*`.
- **Chat, session, WS:** chỉ nhận khi `Origin` là domain của trang nhúng, tức do iframe gọi. Bỏ CORS cho các endpoint này. `GET /config` giữ CORS cho `embed.js`.
- **WS:** run phải có `origin="widget"`, đúng agent của widget, và thuộc cuộc trò chuyện của token gửi kèm.
- **Giải thích trong UI:** "Domain cho phép giới hạn những trang được hiện widget; widget key là công khai nên chi phí được giữ bằng trần theo ngày."

### 5.4 Tiền, quyền và trần (S3, S5, S7)

- Kiểm `can_use_agent` cho chủ widget.
- Thêm `stop_for_org_exit` để tắt widget trên agent của tổ chức khi thành viên rời đi.
- Gói của tổ chức quyết định có được bật widget hay không (`_plan_of`).
- **Trần theo ngày, đếm trong DB** (bảng `widget_usage(widget_id, day, messages)`, `UPSERT … RETURNING`):
  - mặc định 500 tin / ngày / widget (chủ đổi được);
  - 50 tin / ngày / khách (đếm theo token);
  - báo chủ một lần ở mức 80% và một lần ở 100%.
- **Bảo vệ suất chạy đồng thời:** run của widget chỉ được chiếm **tối đa một nửa** số run đồng thời của gói; nửa còn lại dành cho run của chủ, Schedule và Webhook.
- **IP:** dùng `_get_client_ip` cho giới hạn theo IP và cho log.

### 5.5 Trải nghiệm (C4, U1–U4)

- **Markdown an toàn**, tự viết, không thư viện ngoài:
  1. escape toàn bộ HTML trước;
  2. chỉ cho phép đậm, nghiêng, code, khối code, danh sách và link `https` (`target=_blank`, `rel="noopener noreferrer"`).
- `embed.js` đọc `position` từ config; `logo_url` chỉ nhận `https`; link "Powered by" trỏ đúng.
- Tab Widget có **bản xem trước** (iframe trang nhúng, chế độ thử, không tính vào thống kê và trần).
- Đổi tên thống kê: tin nhắn, cuộc trò chuyện, khách.

## 6. Các phase

Mỗi phase: test tự động → thử ngược (mutation) với các rào chắn chính → rà soát bảo mật / tối ưu → chạy thật trên tài khoản chính (thao tác trên trình duyệt, mọi lần chờ có giới hạn) → commit.

| Phase | Việc | Ước lượng | Cổng |
|---|---|---|---|
| **G0 — Chặn rủi ro** | S1 tool đọc mặc định (gỡ, không chạy giả) + chủ bật từng tool; S2 thu hẹp WS; S3 trần theo ngày (DB) + chừa suất cho chủ; S4 `frame-ancestors` theo widget; S5 qua preflight / `can_use_agent` / rời tổ chức; S6; S7 IP thật; S8 bỏ CORS cho chat / WS | 1,5 ngày | Agent có `email_send`: khách không thấy tool đó; WS với run lạ → 4404; vượt trần → 429 có mã, đúng 1 thông báo; đặt domain thì widget **vẫn chạy** trên trang thật, header đúng; request từ `Origin` lạ → 403 |
| **G1 — Hội thoại** | Token khách, `ChatSession(origin=widget)` qua `_send_message_core`, tải lại còn tin, danh sách Cuộc trò chuyện, thông báo cho khách | 1–1,5 ngày | Trình duyệt: "Lan / teal" → hỏi lại → đúng; tải lại vẫn còn; khách khác không thấy; chủ đọc transcript |
| **G2 — Trải nghiệm** | Markdown an toàn, `position` / `logo`, xem trước, thống kê đúng tên | 0,5–1 ngày | Danh sách / đậm / link hiển thị đúng; `<script>` / `<img onerror>` / `javascript:` hiện dưới dạng chữ; nút nằm bên trái khi chọn left |
| **G3 — Tài liệu** | `docs/features/widget.md`, bộ test case | 0,5 ngày | — |

Tổng: **khoảng 3,5–4,5 ngày.** G0 là bắt buộc trước khi khuyến khích nhúng widget lên website thật.

## 7. Kiểm thử chi tiết

- **S1:** agent có `email_send` + `web_search` → danh sách tool của run khách chỉ còn `web_search`; chủ bật `email_send` → có lại; agent có bước phê duyệt → widget từ chối, kèm lý do.
- **S2:** WS với run tạo trong app / agent khác / cuộc trò chuyện khác / token khác → 4404; run của chính khách → stream.
- **S3:**
  - hạ trần xuống 3 → tin thứ 4 → 429 `WIDGET_DAILY_LIMIT`;
  - đúng 1 thông báo ở 80% và 1 ở 100%;
  - sang ngày mới chạy lại;
  - đếm đúng khi có 2 request cùng lúc;
  - run widget không vượt nửa số suất, run của chủ vẫn chạy được khi widget đang bận.
- **S4 / S8:**
  - có domain → `frame-ancestors https://example.com https://*.example.com`; không có → `*`;
  - chat với `Origin` khác domain trang nhúng → 403;
  - `GET /config` vẫn có CORS.
- **S5:** quỹ tổ chức 0 → 402; tổ chức Free → 403; rời tổ chức → widget tắt, chat 404.
- **S7:** sau proxy tin cậy, hai IP trong `X-Forwarded-For` có hai bộ đếm riêng.
- **C1–C3:** lịch sử đưa vào run thứ hai; token khác thì không thấy hội thoại; 51 lượt → cuộc trò chuyện mới; transcript cho chủ.
- **C4:** chuỗi tấn công XSS hiển thị dưới dạng chữ; link `https` mở tab mới.
- **Trình duyệt, tài khoản chính:** trang host thử nhúng widget, trò chuyện nhiều lượt, tải lại, xem trước trong tab, màn hình điện thoại.

## 8. Cần bạn quyết định

1. **Giữ và nâng cấp** *(đề xuất)*, hay bỏ Widget?
2. **Tool cho khách:** mặc định chỉ tool đọc, chủ tự bật từng tool hành động *(đề xuất)*. Có cho khách dùng `code_execute` không? *(đề xuất: không, trừ khi chủ bật)*
3. **Trần mặc định:** 500 tin / ngày / widget, 50 tin / ngày / khách, và widget dùng tối đa một nửa số run đồng thời *(đề xuất)*?
4. **Chủ được đọc transcript** của khách, kèm một dòng thông báo cho khách *(đề xuất)*?
5. **`position` / `logo`:** làm cho chạy *(đề xuất, rẻ)*, hay bỏ khỏi form?
