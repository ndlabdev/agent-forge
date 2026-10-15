# Widget — phân tích và kế hoạch nâng cấp

> Created: 2026-10-15 · Trạng thái: **ĐỀ XUẤT**, chưa viết code.
> Cách phân tích:
> - đọc toàn bộ `api/v1/widgets.py`, `models/agent_widget.py`, `schemas/widget.py`, `static/widget-embed.js`, `static/widget-embed.html`, cùng tab Widget (`WidgetTab`, `ConfigForm`, `EmbedCode`, `Stats`);
> - xem dữ liệu dev;
> - chạy thử thật trên trang nhúng bằng trình duyệt, với agent thử **Widget · Probe** (tài khoản chính, model Gemini).
>
> Ký hiệu bằng chứng: **[thử]** đã tái hiện · **[dữ liệu]** thấy trong DB dev · **[code]** suy ra từ code.

## 1. Kết luận

**Nên giữ và nâng cấp, không bỏ.** Widget là cách duy nhất để agent tiếp xúc với **khách của người dùng** (người truy cập website), đã được ghi trong gói Pro. Không tính năng nào khác thay được: Trigger URL dành cho máy, MCP / A2A dành cho lập trình viên.

Nhưng hiện widget **chưa an toàn để đưa ra công chúng, và chưa thực sự là "chat"**:

- **Không nhớ hội thoại.** Mỗi tin nhắn là một run riêng lẻ. Khách nói tên ở câu 1, hỏi lại ở câu 2, agent không biết. [thử]
- **Danh sách domain cho phép hoạt động ngược.**
  - Đặt `example.com` thì **chính widget thật bị chặn**: request chat đi ra từ iframe trên domain của AgentForge.
  - Một script chỉ cần **tự khai** `Origin: example.com` là lọt qua. [thử]
- **Ai có widget key** (vốn công khai, nằm trong mã nguồn trang web) **và id của một run thì đọc được câu trả lời của run đó**, kể cả run không thuộc widget: run tạo trong app, run của agent khác. [thử]
- **Khách lạ dùng được toàn bộ tool của agent**, kể cả tool có tác dụng phụ (`email_send`, `http_request`, Slack, GitHub, custom tool, MCP) nhân danh chủ agent. [code]
- **Không có trần chi phí** ngoài giới hạn tần suất: 10 tin / phút / IP và 120 tin / phút / chủ, tức tới khoảng 170.000 run mỗi ngày từ một botnet. [code]

## 2. Hiện tại

### 2.1 Luồng

```
Tab Widget ─► POST /agents/{id}/widget (gói trả phí theo người, không theo tổ chức)
               → agent_widgets: widget_key (công khai), allowed_domains, config
Website khách: <script src=".../widget/embed.js" data-widget-key="…">
  embed.js → nút tròn + iframe .../widget/embed/{key}   (trang trên domain AgentForge)
  iframe: GET /widget/{key}/config → tiêu đề, màu, lời chào
          POST /widget/{key}/chat {"message"}   (Origin = domain AgentForge)
             rate limit 10 / phút / (key, IP) + 120 / phút / chủ
             so Origin với allowed_domains · credit + gói CÁ NHÂN · số run đồng thời
             → Run(task = đúng tin nhắn này, origin="widget") → run_agent_task
          WS  /widget/{key}/ws/{run_id}  → text_delta… done(result)
             kiểm: run.user_id == chủ widget
```

### 2.2 Làm tốt — giữ lại

- Câu trả lời hiển thị bằng `textContent`, nên không có XSS từ nội dung model. [code]
- Có giới hạn tần suất theo IP và theo chủ, khoá advisory khi đếm số run đồng thời. [code]
- Chỉ trả cấu hình công khai (tên agent, màu, lời chào), không lộ cấu hình agent. [code]
- Stream từng đoạn câu trả lời qua WebSocket, có thời hạn. [code]

### 2.3 Dữ liệu dev [dữ liệu]

2 widget, 7 cuộc trò chuyện, không widget nào đặt domain. Một widget gắn với agent có tool `file_create`.

## 3. Vấn đề

Ký hiệu mức: 🔴 rủi ro thật · 🟠 sai hoặc thiếu chức năng cốt lõi · 🟡 thiếu.

### 3.1 Bảo mật và tiền

| # | Mức | Vấn đề | Bằng chứng |
|---|---|---|---|
| S1 | 🔴 | **Khách lạ chạy được tool có tác dụng phụ** của agent (gửi email, gọi HTTP, ghi Sheets…), không bị chặn, không phải xác nhận. Prompt injection từ khách thành hành động thật. | [code] run widget không có giới hạn tool |
| S2 | 🔴 | **WebSocket công khai đọc được run không thuộc widget**: chỉ kiểm `run.user_id == chủ widget`, không kiểm run có phải của widget, của agent này, của cuộc trò chuyện này. | [thử] đọc được câu trả lời của một run tạo trong app |
| S3 | 🔴 | **Không có trần chi phí theo ngày**: botnet có thể tiêu tới khoảng 170.000 run mỗi ngày bằng credit của chủ. | [code] |
| S4 | 🟠 | **Danh sách domain sai cơ chế**: so `Origin` của request chat, nhưng request đó đi ra từ iframe trên domain AgentForge, nên đặt domain là widget hỏng; còn script ngoài trình duyệt thì tự khai `Origin` tuỳ ý. Thứ thật sự giới hạn được "trang nào được nhúng" là CSP `frame-ancestors` trên trang nhúng, mà hiện không có. | [thử] D1, D2 |
| S5 | 🟠 | **Tiền và quyền** (cùng lỗi đã sửa ở Webhook): kiểm credit và gói **cá nhân** cho cả agent của tổ chức (run thật trừ quỹ tổ chức); hạ xuống Free vẫn chạy; thành viên đã rời tổ chức vẫn chạy widget trên agent của tổ chức; không đi qua `_preflight_and_create_run`. | [code] |
| S6 | 🟡 | Agent bật "hỏi trước khi dùng tool": run của widget dừng chờ phê duyệt, khách thấy "đang gõ…" tới khi hết giờ. | [code] |

### 3.2 Chức năng chat

| # | Mức | Vấn đề | Bằng chứng |
|---|---|---|---|
| C1 | 🟠 | **Không nhớ hội thoại**: mỗi tin là một run với `task` = đúng tin đó. | [thử] "What is my name?" → "I don't know…" |
| C2 | 🟠 | Tải lại trang là mất hết cuộc trò chuyện. | [code] |
| C3 | 🟠 | **Chủ agent không xem được khách đã hỏi gì**: chỉ có số đếm; các run lẫn trong danh sách Runs, không gom theo cuộc trò chuyện. | [code] |
| C4 | 🟡 | Câu trả lời hiển thị thô: `**đậm**`, danh sách, link đều hiện nguyên ký tự markdown. | [code] |

### 3.3 Giao diện và cấu hình

| # | Mức | Vấn đề | Bằng chứng |
|---|---|---|---|
| U1 | 🟠 | **`position` và `logo_url` không có tác dụng**: form có hai ô này, nhưng trang nhúng không đọc chúng. Vị trí lấy từ thuộc tính `data-position` của thẻ script, mà mã nhúng sinh ra không có. | [code] |
| U2 | 🟡 | Không có bản xem trước trong tab Widget: muốn thử phải dán vào một website. | [code] |
| U3 | 🟡 | Link "Powered by AgentForge" trỏ tới `#`. | [code] |

### 3.4 Liên quan tới tính năng khác

| Tính năng | Ảnh hưởng |
|---|---|
| Chat (`ChatSession`, `_send_message_core`) | Đã có lịch sử hội thoại, stream, nguồn trích dẫn, và **đã được MCP / A2A dùng lại** với `origin`. Widget nên dùng chung (C1–C3) thay vì tự làm. |
| Tool chạy giả (`tools/dry_run.py`) | Đã phân loại sẵn tool có tác dụng phụ, dùng lại được cho S1. |
| `core/agent_access` | `can_use_agent`, `stop_for_org_exit` dùng lại cho S5. |
| Webhook (nguồn `widget`) | Không đổi. |
| Memory theo người | Khách widget không đăng nhập nên không có trí nhớ theo người (M3 chưa làm). Không đổi. |

## 4. Thiết kế

### 4.1 Hội thoại (C1–C3)

- Mỗi khách có một **cuộc trò chuyện**: `ChatSession(origin="widget", widget_id, visitor_id)`, ẩn khỏi sidebar giống MCP / A2A.
- Trang nhúng giữ `visitor_token` (ngẫu nhiên, lưu `localStorage` trên domain của trang nhúng). Server lưu **hash** của token.
- Mỗi tin nhắn đi qua `_send_message_core`: có lịch sử (cắt theo cấu hình chat sẵn có), stream, nguồn trích dẫn.
- Hội thoại hết hạn sau 24 giờ không hoạt động, tối đa 50 lượt.
- Tải lại trang: `GET /widget/{key}/conversation` (kèm token) trả các tin gần nhất.
- Tab Widget có danh sách **Cuộc trò chuyện** (xem transcript, xoá). Khách thấy một dòng thông báo "Cuộc trò chuyện có thể được chủ website xem lại".

### 4.2 Khách lạ được làm gì (S1, S6)

- **Mặc định chỉ tool an toàn**: tool đọc như tìm web, đọc tài liệu, knowledge, đọc PDF. Tool có tác dụng phụ (theo phân loại của `dry_run.py`, gồm cả custom tool và MCP) **bị tắt** cho khách.
- Chủ agent có thể **bật từng tool hành động** cho widget và thấy cảnh báo rõ ràng khi bật.
- Agent cần phê duyệt: tool cần duyệt không được đưa cho khách, nên không bao giờ có run treo chờ.

### 4.3 Chặn đúng chỗ (S2, S4)

- **Domain:** trang nhúng trả header `Content-Security-Policy: frame-ancestors <các domain cho phép, kèm subdomain>`, để trình duyệt chặn site lạ nhúng widget. Request chat thì chỉ nhận khi `Origin` là chính domain AgentForge, tức đi ra từ trang nhúng.
  - Cần nói rõ trong UI: script ngoài trình duyệt vẫn gọi API được (widget key là công khai), nên **trần chi phí (4.4) mới là rào chắn tiền**.
- **WebSocket:** chỉ chấp nhận run có `origin = "widget"`, đúng agent của widget, và thuộc cuộc trò chuyện của `visitor_token` gửi kèm.

### 4.4 Tiền và quyền (S3, S5)

- Tạo run qua `_preflight_and_create_run(agent=…)`: tính đúng quỹ và gói (tổ chức hay cá nhân), số run đồng thời, gói Free → từ chối; kiểm `can_use_agent`; rời tổ chức → widget trên agent của tổ chức tắt (`stop_for_org_exit`).
- **Trần theo ngày** (Redis `INCR`, có hạn dùng):
  - mặc định 500 tin / ngày / widget, chủ đổi được;
  - 50 tin / ngày / khách (token + IP).
- Báo chủ một lần khi chạm 80% và khi chạm 100% trần.

### 4.5 Trải nghiệm (C4, U1–U3)

- **Hiển thị markdown an toàn**: escape toàn bộ HTML trước, sau đó chỉ cho phép đậm, nghiêng, code, khối code, danh sách và link `https` (mở tab mới, `rel=noopener`). Không dùng thư viện ngoài.
- Áp dụng `position` và `logo_url` (logo chỉ nhận `https`); link "Powered by" trỏ đúng địa chỉ.
- Tab Widget có **bản xem trước** (iframe trang nhúng, ở chế độ thử, không tính vào thống kê) và thống kê theo cuộc trò chuyện / tin nhắn.

## 5. Các phase

Mỗi phase: test tự động → rà soát bảo mật / tối ưu → chạy thật trên tài khoản chính (thao tác trên trình duyệt, mọi lần chờ có giới hạn) → commit.

| Phase | Việc | Ước lượng | Cổng |
|---|---|---|---|
| **G0 — Chặn rủi ro** | S1 tool an toàn mặc định; S2 thu hẹp WebSocket; S3 trần theo ngày + thông báo; S4 `frame-ancestors` + chỉ nhận Origin của mình; S5 qua preflight, `can_use_agent`, rời tổ chức thì tắt; S6 | 1–1,5 ngày | Khách không gọi được `email_send`; WebSocket với run lạ → đóng 4404; vượt trần → 429 có lý do; đặt domain thì widget thật vẫn chạy, site lạ không nhúng được |
| **G1 — Hội thoại** | Cuộc trò chuyện của khách qua chat sẵn có; tải lại trang còn tin nhắn; danh sách Cuộc trò chuyện trong tab Widget | 1 ngày | Trình duyệt: "Tên tôi là Lan" → "Tên tôi là gì?" → "Lan"; tải lại vẫn còn; chủ đọc được transcript |
| **G2 — Trải nghiệm** | Markdown an toàn, áp `position` / `logo`, xem trước, thống kê | 0,5–1 ngày | Câu trả lời có danh sách / đậm / link hiển thị đúng; chuỗi `<script>` hiện ra dưới dạng chữ; nút ở bên trái khi chọn left |
| **G3 — Tài liệu** | `docs/features/widget.md`, bộ test case | 0,5 ngày | — |

Tổng: **khoảng 3–4 ngày.** G0 là bắt buộc trước khi khuyến khích ai đó nhúng widget lên website thật.

## 6. Kiểm thử

- **Tool:** agent có `email_send` + `web_search`; khách nhờ gửi email → tool không có trong danh sách của run; tìm web vẫn chạy; chủ bật `email_send` → có lại.
- **WebSocket:** run của app / agent khác / cuộc trò chuyện khác → 4404; run của chính khách → stream.
- **Trần:** hạ trần xuống 3 → tin thứ 4 bị 429 (`WIDGET_DAILY_LIMIT`), đúng 1 thông báo ở 80% và 1 ở 100%; sang ngày mới thì chạy lại.
- **Domain:** có domain → trang nhúng có `frame-ancestors`; widget trên đúng domain chạy; `Origin` lạ → 403; trang host lạ không nhúng được (kiểm header).
- **Tiền / quyền:** quỹ tổ chức 0 → 402; tổ chức Free → 403; thành viên rời tổ chức → widget tắt, chat → 404.
- **Hội thoại:** lịch sử được đưa vào run thứ hai; token khác thì không thấy hội thoại của nhau; hết hạn 24 giờ; tối đa 50 lượt.
- **Markdown:** `<img onerror>` / `<script>` / `javascript:` link → hiển thị dưới dạng chữ; link `https` mở tab mới.
- **Trình duyệt, tài khoản chính:** nhúng thử trên một trang host, trò chuyện nhiều lượt, tải lại, chủ xem transcript, xem trước trong tab, màn hình điện thoại.

## 7. Cần bạn quyết định

1. **Giữ và nâng cấp** *(đề xuất)*, hay bỏ Widget?
2. **Tool cho khách:** mặc định chỉ tool an toàn, chủ tự bật từng tool hành động *(đề xuất)*?
3. **Trần mặc định:** 500 tin / ngày / widget và 50 tin / ngày / khách *(đề xuất)*?
4. **Chủ được đọc transcript** của khách, kèm một dòng thông báo cho khách trong widget *(đề xuất)*?
5. **`position` / `logo`:** làm cho chạy *(đề xuất, rẻ)*, hay bỏ khỏi form?
