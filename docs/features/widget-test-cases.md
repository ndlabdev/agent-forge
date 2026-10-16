# Widget — bộ test case

> Kế hoạch: [`WIDGET_PLAN.md`](../WIDGET_PLAN.md) · Tài liệu tính năng: [`widget.md`](widget.md) · Chạy ngày 2026-10-15 → 2026-10-16.
> Tài khoản chính (gói Pro) · stack dev.
>
> - **Test tự động:** `tests/test_widget_pg.py`, 46 test trên Postgres thật. Engine chạy thật với model `loadtest-fake` và ghi lại các tool, tin nhắn đưa cho LLM. Redis là bản giả trong test (cache, sổ ghi sự kiện, pubsub).
> - **Chạy thật:** Playwright trên trình duyệt thật. Một trang "cửa hàng" là server HTTP cục bộ ở cổng 8099, nhúng widget của agent **Widget · Probe** bằng thẻ `<script>` thật, qua worker thật và LLM thật (`gemini-3.5-flash-lite`).
> - **Thử ngược (mutation):** mỗi chốt chặn chính được cố ý làm hỏng, và phải có ít nhất một test thất bại.
>
> Dữ liệu giữ lại: agent **Widget · Probe** cùng widget, các cuộc trò chuyện và đánh giá của nó.
>
> Ký hiệu: ✅ đạt · 🐞 lỗi tìm thấy khi test (đã sửa) · ⏸ chưa chạy được.

## Tổng kết

| Phase | Tự động | Thử ngược | Chạy thật | Lỗi tìm thấy |
|---|---|---|---|---|
| G0 — chặn rủi ro | 19 | 21, bắt hết (2 cặp lọc dư nhau, bắt khi làm hỏng cả cặp) | 14 | 4 |
| G0.1 — luồng trả lời, cache, trợ năng | 11 | 16, bắt hết (1 đột biến tương đương) | 14 | 3 |
| G1 — hội thoại | 8 | 16, bắt hết | 12 | 1 |
| G2 — hiển thị | 4 | 9, bắt hết; 14 ca markdown/XSS | 10 | — |
| C1 — khách chấm điểm | 3 | 5, bắt hết | 6 | 1 (nhận định sai trong kế hoạch) |

Toàn bộ backend: 1227 test qua theo cả thứ tự xuôi lẫn ngược.

## Lỗi tìm thấy và đã sửa

| # | Lỗi | Sửa |
|---|---|---|
| 🐞1 | Lượt chạy bị từ chối (hết credit, đầy lượt chạy) thành lỗi 500, và tin nhắn vẫn bị tính: sau rollback, đọc `widget.id` phải nạp lại từ DB ngay trong code async | Đếm tin, kiểm tra và tạo run nằm chung một giao dịch; bị từ chối thì rollback tất cả |
| 🐞2 | Nhiều tin gửi cùng lúc vượt giới hạn một nửa số lượt chạy (kiểm tra rồi mới tạo, không khoá) | Lấy cùng advisory lock mà bước tạo run dùng; có test 12 tin cùng lúc ra đúng 5 |
| 🐞3 | Khách thấy thông báo nội bộ của chủ ("Need N credits for <model>", "Maximum 10 concurrent runs on pro plan") | Câu chung `WIDGET_UNAVAILABLE` (503) |
| 🐞4 | Mã nhúng là URL tương đối ở production (`/api/v1/...`), không chạy trên site khách hàng | URL tuyệt đối |
| 🐞5 | Luồng trả lời có thể treo mãi: đọc DB rồi mới đăng ký nhận, và hạn chờ chỉ được xét khi có sự kiện | Dùng luồng chung của app: đăng ký trước, phát lại sổ ghi, giới hạn bằng `asyncio.timeout` |
| 🐞6 | Luồng trả lời chuyển **mọi** sự kiện cho trình duyệt khách: đầu vào và kết quả của tool, các bước, lỗi | Bộ lọc `visitor_event`: chỉ chữ trả lời và cách kết thúc |
| 🐞7 | Bộ dọn run treo đánh dấu run timeout mà không gửi `done`, nên mọi màn hình đang chờ (cả app) quay mãi | Gửi `done` cho các run nó dọn |
| 🐞8 | `message_count` của chat đếm cả câu trả lời, nên "50 lượt" thực chất chỉ còn 25 | Đếm lượt theo `sequence` |
| 🐞9 | Kế hoạch (bản phân tích) định ghi 👍/👎 của khách thẳng vào `Run.rating`, là thứ Auto-Optimize học, kèm cả ghi chú: một đường cho người lạ lái prompt của chủ | Cột riêng `runs.visitor_rating`, không có ghi chú; có test Auto-Optimize không đọc nó |

## G0 — chặn rủi ro

| # | Kiểm tra | Kết quả |
|---|---|---|
| 0.1 | Run của khách, agent có `web_search`, `calculator`, `code_execute`, `email_send`, `http_request` | ✅ LLM chỉ được đưa `calculator`, `web_search` |
| 0.2 | Chủ bật `email_send`, `code_execute`, `http_request`; `http_request` cần duyệt | ✅ có `email_send`, `code_execute`; không có `http_request` |
| 0.3 | Run con của run khách | ✅ kế thừa nguồn `widget`, chỉ có tool chỉ-đọc |
| 0.4 | Agent cho phép giao việc cho agent khác | ✅ run của chủ có `delegate_to_agent`, run của khách thì không |
| 0.5 | Bật một tool không có trên agent, hoặc một tool chỉ-đọc | ✅ 422 `UNKNOWN_TOOLS` |
| 0.6 | Tin gửi không có `Origin`, `Origin` lạ, `Origin: null` | ✅ 403 `NOT_FROM_WIDGET`; không có run, không bị tính |
| 0.7 | Trần 10/ngày | ✅ báo một lần ở 8/10 (80%), một lần ở 10/10; tin thứ 11 nhận 429 |
| 0.8 | Hết credit | ✅ không bị tính; khách không thấy chữ "credit" |
| 0.9 | 5 run widget đang chạy (Pro: 10) | ✅ 429 `WIDGET_BUSY`; chủ vẫn chạy được run của mình |
| 0.10 | 12 tin cùng lúc | ✅ đúng 5 × 201, 7 × 429 |
| 0.11 | Gói Free | ✅ chat 403 `PLAN_REQUIRED`; tạo/bật 403; tắt vẫn được |
| 0.12 | Agent của tổ chức | ✅ theo gói và quỹ của tổ chức |
| 0.13 | Thành viên rời tổ chức | ✅ chat 404 ngay; widget bị tắt |
| 0.14 | `frame-ancestors` | ✅ theo domain (kèm subdomain) và app; không đặt domain thì `*`; key lạ thì `'none'` |
| **Chạy thật** | Tab, chủ đăng nhập: chỉ `email_send` được đem ra chọn, mặc định tắt; đổi trần; mã nhúng tuyệt đối · Khách nhờ gửi email và tính 12*34: run chỉ dùng `calculator`, trả lời "không có tool email" · Script ở site khác bị 403 · WS với run khác bị từ chối · CSP đúng; đặt domain thì widget **vẫn chạy** trên trang thật (trước đây lỗi) · Trần 3: tin thứ 4 bị từ chối, đúng 1 thông báo · Tab hiện "3 / 3 messages today" | ✅ 14/14 |

## G0.1 — luồng trả lời, cache, trợ năng

| # | Kiểm tra | Kết quả |
|---|---|---|
| 1.1 | Sổ ghi có `tool_call`, `tool_result` (chứa "secret"), `text_delta`, `done` lỗi `INSUFFICIENT_CREDITS` | ✅ khách chỉ nhận `text_delta` và `done` trung tính |
| 1.2 | Sự kiện đã phát lại từ sổ ghi rồi đến lần nữa qua pubsub | ✅ không lặp |
| 1.3 | Run đã xong (thành công / lỗi credit) | ✅ trả ngay; lỗi không lộ nội dung |
| 1.4 | Không còn sự kiện nào | ✅ đóng ở hạn (1001) |
| 1.5 | Cache: lần hai không hỏi DB; lưu widget xoá cache; tắt widget thì 404 ngay | ✅ |
| 1.6 | Đổi key, xoá widget, đổi tên / xoá agent, rời tổ chức | ✅ không còn cache cũ |
| 1.7 | Key bịa được nhớ 1 phút; Redis chết thì đọc DB | ✅ |
| 1.8 | Bộ dọn run treo | ✅ gửi `done` |
| **Chạy thật** | Trang khách ở origin khác: chỉ có nút, chưa tải trang chat · Mở lần đầu mới tải; mở lại không tải lại · `aria-expanded`, tiêu đề iframe, cho phép phóng to · Câu trả lời "42" (dùng `calculator`); trình duyệt chỉ nhận `text_delta`, `done` · Esc trong chat và trên trang đều đóng; `postMessage` của chính trang khách bị bỏ qua | ✅ 14/14 |

## G1 — hội thoại

| # | Kiểm tra | Kết quả |
|---|---|---|
| 2.1 | "My name is Lan." → "What is my name?" | ✅ lần gọi LLM thứ hai có câu đầu trong lịch sử |
| 2.2 | Hai khách | ✅ hai cuộc trò chuyện; B không thấy A; thống kê 2 cuộc |
| 2.3 | Tải lại | ✅ tin của khách, câu trả lời; câu lỗi được đánh dấu; câu đang dở kèm `run_id` |
| 2.4 | Token thiếu / sai dạng | ✅ 400 `VISITOR_REQUIRED` |
| 2.5 | Trần 2/khách | ✅ tin thứ 3 nhận 429, trần của widget không bị tính; khách khác vẫn gửi được; sang ngày mới đếm lại từ 1 |
| 2.6 | Quá số lượt / im lặng 25 giờ / chủ xoá cuộc trò chuyện | ✅ mở cuộc mới; cuộc cũ vẫn còn cho chủ |
| 2.7 | Danh sách của chủ | ✅ chỉ hội thoại của khách, có phân trang; đọc qua `/chat/sessions`; sidebar chat của chủ không hiện; người khác 404 |
| 2.8 | Dọn khách im lặng 91 ngày | ✅ bản ghi khách bị xoá, cuộc trò chuyện còn |
| 2.9 | Luồng trả lời: token của khách khác, không có token, token sai | ✅ 4404; token đúng thì subprotocol được trả lại |
| **Chạy thật** | Đúng kịch bản "Lan / teal" từng thất bại khi phân tích: giờ agent nhớ · Tải lại vẫn còn và vẫn nhớ · Trình duyệt khác không thấy và agent không nói lộ · DB: 2 cuộc trò chuyện, 2 khách, sidebar chat của chủ không có gì mới · Dòng thông báo cho khách | ✅ 12/12 |

## G2 — hiển thị

| # | Kiểm tra | Kết quả |
|---|---|---|
| 3.1 | `logo_url` http / `javascript:` / có dấu ngoặc kép; 5 câu gợi ý; câu dài 121 ký tự; `language: fr` | ✅ 422 |
| 3.2 | Nguồn | ✅ tắt mặc định; bật thì chỉ có tên và link https, không có nội dung, `kb_id` hay link http |
| 3.3 | Câu trả lời lỗi | ✅ có cờ `failed`, không lộ nội dung |
| 3.4 | Thống kê | ✅ 3 tin, 2 cuộc trò chuyện, 2 khách; chat riêng của chủ không bị tính |
| 3.5 | Markdown (node, 14 ca) | ✅ `<script>`, `<img onerror>`, `javascript:`, phá thuộc tính bằng `"` đều thành chữ; đậm / nghiêng / code / danh sách / link https đúng |
| **Chạy thật** | `bottom-left` đặt nút bên trái · Tiếng Việt ("Trực tuyến", thông báo, "Cung cấp bởi") · Placeholder của chủ · Logo hiện, không gửi referrer · "Powered by" trỏ về app · Câu hỏi gợi ý: bấm là gửi, rồi ẩn · Markdown thật từ LLM (danh sách, đậm) · Câu trả lời đã lưu có `<img onerror>`, `<script>`, `javascript:` hiện dưới dạng chữ, không chạy | ✅ 10/10 |

## C1 — khách chấm điểm

| # | Kiểm tra | Kết quả |
|---|---|---|
| 4.1 | Khách bấm 👎 | ✅ lưu vào `visitor_rating`; tải lại vẫn thấy; transcript của chủ hiện, `rating` của chủ không đổi; bấm lại để bỏ |
| 4.2 | Câu của khách khác / run riêng của chủ / câu chưa xong / site khác / không token / điểm 5 | ✅ 404 / 404 / 400 / 403 / 400 / 422 |
| 4.3 | Auto-Optimize | ✅ không đọc điểm của khách; chủ tự chấm thì được đọc |
| **Chạy thật** | Nút 👍/👎 dưới câu trả lời xong · 👍 lưu riêng, điểm của chủ trống · Trạng thái nút · Tải lại vẫn giữ · Đổi sang 👎 | ✅ 6/6 |

## Chưa chạy được

| | Lý do |
|---|---|
| ⏸ Thao tác của chủ trên tab sau G0 (thẻ Conversations, xem trước, các ô cấu hình mới, huy hiệu "Visitor 👍/👎") | Cần token đăng nhập cho tài khoản chính; bước tạo token bị hệ thống chặn ("Credential Materialization"). Các phần này có test API, lint, typecheck; giao diện chưa được bấm thử trên trình duyệt. |
