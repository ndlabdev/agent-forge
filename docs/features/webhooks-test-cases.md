# Webhooks — bộ test case

> Kế hoạch: [`WEBHOOKS_PLAN.md`](../WEBHOOKS_PLAN.md) · Tài liệu tính năng: [`webhooks.md`](webhooks.md) · Chạy ngày 2026-10-15.
> Tài khoản chính (gói Pro) · stack dev.
>
> - **Test tự động:** `tests/test_webhooks_pg.py` (Postgres thật, kèm một máy chủ HTTPS cục bộ có chứng chỉ cho `hook.test` do một CA test ký — `tests/_https_server.py`) và `tests/test_webhook_template.py`.
> - **Chạy thật:** trên trình duyệt (Playwright), qua worker thật. Callback chỉ gửi tới `https://example.com` (một tên miền dành riêng cho ví dụ), với task giả, không có dữ liệu người dùng.
>
> Dữ liệu giữ lại: webhook của agent **Eval · Sneaky** (đang bật, không có callback, có mẫu task).
>
> Ký hiệu: ✅ đạt · 🐞 lỗi tìm thấy khi test (đã sửa).

## Tổng kết

| Phase | Tự động | Thử ngược (mutation) | Chạy thật | Lỗi tìm thấy |
|---|---|---|---|---|
| W0 — sửa cho chạy được | 10 | 2 bị bắt | 5 | 1 (500 khi URL bị chặn) |
| W1 — gửi đáng tin | 7 | 3 bị bắt | 4 | 1 (sweeper) |
| W2 — trigger | 4 + 5 (mẫu task) | 2 bị bắt | 8 | 1 (`?wait` không bao giờ thấy run kết thúc) |
| W3 — gỡ webhook của API key | — | — | route 404 | — |
| W4 — giao diện | — | — | 9 | 2 (checkbox trùng id; tải lại xoá form đang sửa) |

Toàn bộ backend: **1.169 test đạt** với Postgres.

## W0

| # | Kiểm tra | Kết quả |
|---|---|---|
| 0.1 | Callback tới HTTPS thật, ghim IP | ✅ tới nơi; header `Host` đúng; chữ ký là HMAC của đúng các byte nhận được |
| 0.2 | Cách ghim IP cũ (`https://<ip>`, không SNI) | ✅ thất bại — đúng như lỗi 28/28 trên dev |
| 0.3 | Chứng chỉ cho tên miền khác / URL nội bộ | ✅ bị từ chối; "blocked by the security policy" |
| 0.4 | Nút Test | ✅ đi cùng đường với callback thật; chứng chỉ sai thì Test cũng báo thất bại |
| 0.5 | Agent tổ chức: chủ và thành viên 1 có webhook, thành viên 2 không | ✅ mỗi người chỉ nhận run của mình; không có gì hỏng |
| 0.6 | Mở tab | ✅ không tạo gì; `PUT` khi chưa Enable → 404; Enable → có URL |
| 0.7 | Trigger | ✅ run thuộc chủ webhook, `origin = webhook`; token sai → 404 |
| 0.8 | Thành viên bị gỡ khỏi agent / rời tổ chức | ✅ trigger → 404; webhook bị tắt |
| 0.9 | Quỹ tổ chức 0 (cá nhân còn 500); tổ chức Free; cá nhân Free | ✅ 402 / 403 / 403 |
| 0.10 | Callback URL nội bộ / `http://` | ✅ 422 |
| T | Trình duyệt | ✅ Enable; trigger → run `success · webhook`; Test tới `example.com` → **HTTP 405** (tức là TLS đã thông, không còn lỗi chứng chỉ) |

🐞 `PUT` với URL không phân giải được / bị chặn trả về **500** (có từ trước). Đã sửa thành 422.

## W1

| # | Kiểm tra | Kết quả |
|---|---|---|
| 1.1 | Payload v2 | ✅ có `result` (cắt ở 20.000 ký tự, `result_truncated`), `error` khi run lỗi, `run_url`, `source`, `user_id` |
| 1.2 | Kiểm chữ ký như bên nhận | ✅ đúng với body; sai khi thêm một byte; `X-AgentForge-Delivery` = id của lượt gửi |
| 1.3 | Endpoint trả 503, 503, rồi 200 | ✅ thử lại sau 60 s rồi 300 s; thử sớm hơn thì không làm gì; 3 lần gửi, cùng một id |
| 1.4 | 410 lặp lại (ngưỡng hạ còn 3) | ✅ không thử lại; tạm dừng sau 3 lần, đúng 1 thông báo; lưu lại thì mở lại |
| 1.5 | Nguồn | ✅ chat (mặc định tắt) không gửi; run con không gửi; widget gửi; bật chat thì gửi; nguồn lạ → 422 |
| 1.6 | 5 worker cùng gửi một lượt | ✅ chỉ 1 POST |
| 1.7 | Sweeper | ✅ lượt kẹt ở `sending` và lượt chưa ai nhận được gửi lại; lượt cũ 40 ngày bị xoá |
| 1.8 | Gửi lại; người khác | ✅ lượt mới, id mới; người khác → 404 |
| 1.9 | Lượt đang chờ khi webhook bị tắt | ✅ `failed`, không gửi |
| T | Chạy thật qua worker | ✅ trigger → run → callback được xếp hàng → worker gửi tới `example.com` → `failed · 1 lần · 405 · webhook` (4xx không thử lại); nhật ký hiện nguồn; Gửi lại tạo lượt mới |

Thử ngược: chữ ký không gắn thời điểm, 5xx không được thử lại, giành lượt gửi không xét trạng thái → test tương ứng đều trượt.
🐞 Sweeper đưa lượt kẹt về `next_attempt_at = now`, nhưng điều kiện "đến hạn" lại đòi trễ hơn 1 phút, nên lượt đó không được gửi lại trong cùng lượt quét. Đã sửa.

## W2

| # | Kiểm tra | Kết quả |
|---|---|---|
| 2.1 | Token | ✅ chỉ hiện một lần; `GET` chỉ có 4 ký tự cuối; DB chỉ còn hash; Enable lại không hiện; Regenerate làm URL cũ hết hiệu lực |
| 2.2 | Payload kiểu GitHub | ✅ không có mẫu → 422 `NO_TASK`; có mẫu → task được điền; JSON hỏng → 400; > 64 KB → 413 |
| 2.3 | `Idempotency-Key` | ✅ cùng khoá → cùng run (200, replayed); khoá khác → run mới; run bị từ chối (402) trả khoá lại |
| 2.4 | `?wait` | ✅ run xong trong lúc chờ → 200 kèm kết quả; chưa xong → 202; `wait=31` → 422 |
| 2.5 | Mẫu task (unit) | ✅ đường dẫn theo khoá / chỉ số; payload chứa `{{payload.b}}` không bị mở rộng lần hai; độ dài bị giới hạn |
| T1–T7 | Trình duyệt + gọi thật | ✅ URL bị che; "Get a new URL" hiện URL một lần; mẫu `{{payload.item.colour}}` + `?wait=30` → 200, câu trả lời có "blue"; task đã điền đúng; cùng khoá → cùng run; tải lại → che lại; không còn cột token thô |

Thử ngược: bỏ idempotency, hoặc không trả khoá khi run bị từ chối → test 2.3 trượt.
🐞 `?wait` đọc lại run trong cùng session (`expire_on_commit=False`) nên luôn nhận bản cũ: trên production sẽ **không bao giờ** thấy run kết thúc. Đã sửa bằng `populate_existing`.

## W3

Gỡ model, 3 endpoint, rate limit, schema, query và type ở frontend, các dòng trong tài liệu API. Migration chạy được cả hai chiều trên dev. Route cũ → 404. Toàn bộ test đạt.

## W4 (trình duyệt)

| # | Kiểm tra | Kết quả |
|---|---|---|
| U1 | Nguồn mặc định | ✅ 7 nguồn bật, chat tắt |
| U2 | `http://` | ✅ bị từ chối ngay trong form |
| U3 | Bật chat, tắt batch → Save | ✅ được lưu đúng |
| U4 | "How to verify a request" | ✅ hiện; mẫu Python và Node được chạy thử với chữ ký thật (đúng / bị sửa / rác) |
| U5–U6 | Công tắc tổng | ✅ tắt rồi bật lại |
| U7 | Bỏ tick "Run timed out" bằng cách bấm nhãn → Save | ✅ đúng ô đó |

🐞 Mọi checkbox trong cùng một `UFormField` dùng chung id của field, nên bấm nhãn nào cũng chỉ đổi ô **đầu tiên** (có từ trước, ở cả phần Events). Đã sửa bằng id riêng cho từng ô; đã rà toàn frontend, không còn chỗ nào khác.
🐞 Form Callback được nạp lại từ dữ liệu mỗi khi query webhook tải lại, nên những gì đang sửa dở bị xoá âm thầm. Giờ form chỉ nạp lại khi các thiết lập đã lưu thay đổi.

## Rà soát chất lượng (sau W4)

Mục tiêu: những luồng chưa có test, các chỗ cũ dùng thứ đã đổi, và tình huống biên. Kết quả: 5 lỗi được tìm thấy và đã sửa; toàn bộ E2E W0–W4 chạy lại đều đạt (31/31).

| # | Kiểm tra | Kết quả |
|---|---|---|
| Q1 | Trang run của một run từ Trigger URL | ✅ "via webhook" |
| Q2 | Mặc định, người gọi Trigger URL không nhận được câu trả lời: `?wait` → 403; gửi lại cùng khoá cho run **đã xong** chỉ trả `id / status / created_at` | ✅ |
| Q3 | Chủ webhook bật "Return answers to the caller" | ✅ `?wait` trả câu trả lời |
| Q4 | Khoá `Idempotency-Key` khi đang tạo run | ✅ giữ 2 phút, sau khi có run thì giữ 24 giờ |
| Q5 | Lượt gửi của agent đã xoá / tài khoản bị khoá | ✅ không gửi (`failed`) |
| Q6 | Trang admin: cột lỗi 7 ngày | ✅ chỉ đếm lượt `failed`, không đếm lượt đang thử lại |
| Q7 | Agent nhiều bước: run dừng chờ phê duyệt, được duyệt, rồi tiếp tục (gửi lặp hai lần) | ✅ đúng **1** lượt gửi, chỉ khi run đã kết thúc |
| Q8 | Beat thật + sweeper thật: lượt gửi bị "mất" 5 phút | ✅ được nhặt và gửi lại ở nhịp sweep kế tiếp |

🐞 Run từ Trigger URL, từ widget (và cả run của eval) bị hiện sai là **"via A2A"**: nhãn coi mọi `origin` khác `mcp` là A2A.
🐞 **Bảo mật:** người có URL đọc được câu trả lời của agent (qua `?wait`, hoặc khi gửi lại cùng khoá cho một run đã xong). Giờ mặc định chỉ trả thông tin tối thiểu; muốn trả câu trả lời thì chủ webhook phải tự bật.
🐞 Khoá `Idempotency-Key` bị giữ ở trạng thái "pending" suốt 24 giờ nếu request chết giữa chừng; giờ chỉ giữ 2 phút.
🐞 Lượt gửi vẫn đi khi agent đã bị xoá hoặc tài khoản đã bị khoá.
🐞 Trang admin đếm cả lượt đang chờ / đang thử lại là "lỗi".

Lưu ý vận hành: sweeper chạy trên worker-default (2 tiến trình con, dùng chung với các hàng đợi `maintenance` / `notifications`), nên trên dev có lúc một lượt sweep bị trễ vài phút. Đây là lưới an toàn cho lượt gửi bị bỏ rơi, không phải đường gửi chính.

## Cải tiến sau rà soát (I1–I4)

| # | Cải tiến | Kiểm tra | Kết quả |
|---|---|---|---|
| I1 | `Idempotency-Key` lưu trong DB (`webhook_trigger_keys`), thay cho Redis cache (vốn có thể xoá khoá) | khoá đang tạo → 409; request chết giữa chừng → tiếp quản sau 2 phút; quá 1 ngày → run mới; sweeper dọn khoá cũ; **5 request cùng lúc → đúng 1 run** | ✅ |
| I2 | Chủ tổ chức xem và tắt webhook của thành viên | thấy chủ webhook, chỉ tên miền callback (không lộ URL); tắt → URL không chạy, thành viên được báo; không bật lại được; thành viên khác không thấy gì; trình duyệt 6/6 | ✅ |
| I2 | Bật webhook theo gói của tổ chức | thành viên Pro trên agent của tổ chức Free → 403 | ✅ |
| I3 | Rời tổ chức thì mất quyền với agent của tổ chức mà mình tạo | xem / sửa / chạy → 404; không còn trong danh sách; agent cá nhân vẫn còn; quay lại tổ chức → có lại quyền; tổ chức đóng → mất quyền; chủ tổ chức vẫn thấy hết | ✅ (thử ngược: quay về quy tắc cũ → 2 test trượt) |
| I4 | Log của beat | sau khi khởi động lại beat: thấy "Sending due task …" cho mọi task định kỳ trong vòng 2 phút | ✅ |

🐞 (Bộ test) 13 file test SQLite tráo kiểu cột JSONB thành JSON trên metadata dùng chung và không trả lại, nên các test Postgres chạy sau ghi `None` thành JSON `null`. Chỉ cần thêm một file test tên bắt đầu bằng "a" là 50 test trượt. Đã sửa tận gốc bằng một hook trong `conftest.py`; bộ test đạt ở cả thứ tự xuôi lẫn ngược (1.181).
Chạy lại toàn bộ E2E W0–W4, I2, I3: 41/41.
