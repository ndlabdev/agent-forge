# Notifications — kế hoạch nâng cấp

Ngày 2026-10-27. Bạn yêu cầu: "Tiếp tục nâng cấp / cải tiến các tính năng, giao diện UI/UX trang Notification".

Tôi đối chiếu trang, chuông, API và mọi chỗ trong code tạo thông báo với dữ liệu thật:

| Tài khoản | Thông báo | Chưa đọc |
|---|---|---|
| Tài khoản chính | 207 | 206 |
| Demo | 208 | 208 |

Ảnh "trước" là tài khoản demo, dữ liệu thật.

## 1. Hiện trạng

### 1.1 Không ai đọc, vì quá nhiều và quá giống nhau
- Tài khoản chính trong 10 ngày qua: 99 alert, 41 "run thành công", 39 "run lỗi", 14 "lịch chạy bị bỏ qua", 4 "lịch chạy tạm dừng".
- Phần lớn nói về cùng một chuyện: Meeting Summarizer hết quota. Mỗi run lỗi sinh một thông báo, cộng thêm alert, cộng thêm "lịch chạy tạm dừng".
- Gộp theo (loại, đối tượng, ngày), 207 dòng còn **46 dòng**.
- Không có gì phân biệt "cần bạn làm" (một tool chờ duyệt, một MCP server hỏng) với "để biết" (một run thành công, một bản cập nhật trong Gallery).

### 1.2 Thông báo không nói rõ nó là gì, và không dẫn đi đâu
- **Thiếu nhãn.** Code backend tạo khoảng **30 loại** thông báo; frontend chỉ có nhãn và biểu tượng cho 12 loại. Các loại còn lại hiện tên thô (`alert_triggered`, `mcp_server_error`, `schedule_skipped`) với biểu tượng chuông chung.
- **Thiếu liên kết.** Chỉ thông báo có `run_id` mới dẫn tới đâu đó (trang run). Alert, MCP server, lịch chạy, eval, batch, Gallery, approval đều không có liên kết. Model `Notification` chỉ có `agent_id` và `run_id`.
- **Lỗi dấu câu.** "Lịch chạy tạm dừng" ghi "has no credits left**..** Fix the cause": thông điệp lỗi đã có dấu chấm, câu ghép lại thêm một dấu nữa.
- **Lỗi hiển thị.** Thông báo MCP hiện nguyên chuỗi `Couldn&#x27;t reach the server`. Nguyên nhân: `tools/mcp/health.py` gọi `html.escape()` cho nội dung trong app, trong khi Vue tự escape khi hiển thị.

### 1.3 Chậm và khó thấy
- **Chuông chỉ có ở Dashboard.** Mục Notifications ở sidebar không hiện số chưa đọc.
- **Chỉ run được đẩy realtime.** Thông báo run (xong / lỗi / hết giờ) được đẩy realtime qua `user:{id}`. Mọi loại khác (approval, alert, MCP, lịch chạy, eval…) chỉ hiện khi chuông tự hỏi lại, **5 phút một lần**.
- **Giới hạn 200 thông báo mỗi người chỉ áp ở một chỗ.** Chỉ đường thông báo run làm việc này; các đường khác tạo thông báo không giới hạn.

### 1.4 Kiểm soát
- Settings › Notifications chỉ có công tắc email chung, push, digest và report. Các mô tả ở đó chỉ nói về "agent runs".
- Không tắt được cả một loại thông báo, ví dụ "run thành công" cho mọi agent. Hiện chỉ tắt được theo từng agent, ở tab Alerts của agent đó.
- Trên trang chỉ lọc được All / Unread. Không lọc theo loại, không tìm kiếm, không xoá.
- Axe báo lỗi tương phản: nút "All" và badge chữ 8px.

## 2. Kịch bản

1. **Mở app:** có gì cần tôi làm không? Một tool chờ duyệt, một MCP server hỏng, một alert đang mở. Mỗi thứ bấm một lần là tới đúng chỗ.
2. **Một agent hỏng liên tục:** thấy một dòng "Meeting Summarizer: 4 run lỗi hôm nay, lịch chạy tạm dừng", không phải 4 dòng.
3. **Đang ở một trang bất kỳ:** thấy chuông đổi số ngay khi có approval hay alert, không phải đợi 5 phút.
4. **Quá nhiều thông báo "run thành công":** tắt cả loại đó cho mọi agent, ngay từ một thông báo.
5. **Tìm lại** thông báo về một agent, hoặc một loại thông báo, của tuần trước.

## 3. Chấm điểm: 12 / 40

| Tiêu chí | Điểm | Vì sao |
|---|---|---|
| Mỗi thông báo rõ ràng (loại, đối tượng) | 1 | Tên thô, biểu tượng chung, chữ bị escape |
| Đi tới việc cần làm | 1 | Chỉ run có liên kết |
| Lọc, tìm, phân loại | 1 | Chỉ All / Unread |
| Ít nhiễu (gộp, quan trọng trước) | 1 | Dòng trùng lặp; 206/207 chưa đọc |
| Kịp thời (realtime, chuông ở mọi trang) | 2 | Chỉ run realtime; chuông chỉ ở Dashboard |
| Kiểm soát (tắt theo loại) | 2 | Chỉ công tắc email chung và theo từng agent |
| Thứ bậc thị giác | 2 | Mọi dòng như nhau |
| Hoàn thiện (a11y, điện thoại) | 2 | Lỗi tương phản |

Mục tiêu: ≥ 34.

## 4. Ba hướng (canvas)

Canvas: https://claude.ai/artifact/EwWN2bJgrBYpz7GSbXePhJ. Có 4 board: khảo sát hiện trạng, A, B, C; tất cả dùng dữ liệu thật của tài khoản chính.

| | A · Hộp thư theo nhóm | B · "Cần bạn" trước, rồi dòng thời gian | C · Gộp theo đối tượng |
|---|---|---|---|
| Bố cục | Trái: các nhóm có số đếm (Cần bạn, Run, Cập nhật, Tài khoản). Giữa: danh sách theo ngày, việc lặp lại gộp "×4" | Đầu trang là thẻ những việc đang chờ (approval, alert, MCP hỏng). Bên dưới là mọi thông báo theo thời gian | Mỗi ngày, mỗi đối tượng một thẻ: "Meeting Summarizer: 4 run lỗi, lịch chạy tạm dừng, 1 alert". Mở thẻ để xem từng dòng |
| K1 cần làm gì | ✓ (nhóm "Cần bạn") | ✓✓ | ✓ |
| K2 bớt nhiễu | ✓✓ | ✓ | ✓✓ |
| K5 tìm lại | ✓✓ (nhóm + tìm) | ✓ | ✓ |
| Rủi ro | Thấp | Trùng với "Needs you" của Dashboard | Khó đọc khi một đối tượng có nhiều loại |

**Đề xuất: A**, gộp việc lặp lại theo (loại, đối tượng, ngày).

Đi kèm với hướng nào cũng có:
- chuông và số chưa đọc ở mọi trang;
- mọi loại thông báo đều được đẩy realtime;
- mỗi thông báo có nhãn, biểu tượng, liên kết riêng, và nút "Tắt loại này".

## 5. Thay đổi backend

| # | Thay đổi | Vì sao |
|---|---|---|
| N1 | Một **danh mục loại** (`core/notify.py`): mỗi loại có nhóm, nhãn, biểu tượng, mức độ. Frontend đọc từ API. Thêm một test kiểm tra mọi `event=` trong code đều có trong danh mục | Hết tên thô; không còn lệch giữa backend và frontend |
| N2 | Thêm cột `link` vào `Notification`; mỗi nơi tạo thông báo đặt liên kết tới đúng chỗ (alert → sự cố, MCP → server, lịch chạy → tab Schedules…). Điền bù cho thông báo cũ khi suy ra được | Kịch bản 1 |
| N3 | Một hàm `notify()` duy nhất: lưu, giới hạn 200, và đẩy realtime sau khi commit | Kịch bản 3; giới hạn ở mọi đường |
| N4 | `GET /notifications`: lọc theo nhóm, loại, agent, chữ; đếm theo nhóm; trả về đã gộp (loại, đối tượng, ngày) kèm số lần | Kịch bản 2 và 5 |
| N5 | Tắt theo loại: `user.notification_mutes` (in-app / email / push). "Tắt loại này" từ một thông báo; quản lý trong Settings | Kịch bản 4 |
| N6 | Bỏ `html.escape` trong nội dung thông báo trong app (MCP và các chỗ khác); bỏ dấu chấm thừa | Lỗi hiển thị |
| N7 | Xoá thông báo đã đọc; "đánh dấu đã đọc" theo nhóm | Dọn dẹp |

## 6. Các giai đoạn

| Giai đoạn | Việc | Kiểm thử |
|---|---|---|
| **NT0 — sửa lỗi** | N6; giới hạn 200 ở mọi đường | Test |
| **NT1 — danh mục, liên kết, notify()** | N1, N2, N3 (migration thêm `link`) | Test PG; test "mọi event đều có trong danh mục" |
| **NT2 — API** | N4, N5, N7 | Test PG |
| **NT3 — giao diện** | Hướng đã chọn; chuông ở mọi trang; số chưa đọc ở sidebar; Settings › Notifications | E2E thao tác thật, axe, 390 px |
| **NT4 — kết thúc** | `docs/features/notifications.md`; ảnh trước / sau, chấm lại; bạn duyệt rồi mới commit giao diện | — |

## 7. Cần bạn quyết định

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q1 | Hướng nào? | **A**, gộp lặp lại |
| Q2 | "Run thành công" mặc định có thông báo không? (hiện là không, theo từng agent) | Giữ là không; thêm "Tắt loại này" cho mọi loại |
| Q3 | Một run lỗi đã có alert hoặc "lịch chạy tạm dừng" cho cùng agent: có còn báo từng run lỗi nữa không? | Vẫn báo, nhưng gộp thành một dòng mỗi ngày |
| Q4 | Thông báo cũ: điền bù liên kết cho những cái suy ra được? | Có, không xoá gì |
| Q5 | Chuông đặt ở đâu trên mọi trang? | Góc trên của sidebar, cạnh tên app; trên điện thoại, trong thanh trên cùng |
| Q6 | Giữ tối đa bao nhiêu thông báo mỗi người? | 500, và 90 ngày |

**Bạn chọn "dựa theo đề xuất và triển khai" (2026-10-27).**
- Q1: hướng A, có gộp lặp lại.
- Q2: "run thành công" vẫn tắt mặc định, thêm nút "Tắt loại này".
- Q3: vẫn báo từng run lỗi, gộp theo ngày.
- Q4: liên kết cho thông báo cũ, không xoá gì.
- Q5: chuông ở góc trên của sidebar.
- Q6: 500 thông báo, 90 ngày.

## 8. Tiến độ

### NT0: sửa lỗi (xong, 1f18c4a)
- Thông báo trong app là text thô. 11 chỗ từng escape HTML vào text thông báo; email vẫn tự escape.
- "Lịch chạy tạm dừng" không còn hai dấu chấm.

### NT1 + NT2: danh mục, liên kết, realtime, API (xong; d19476d, 478dd1e)
- Danh mục loại nằm ở `core/notify.py`, gồm 36 loại. Một test kiểm tra mọi `event=` trong code đều có trong danh mục.
- Mỗi thông báo có liên kết. Các thông báo cũ dùng liên kết suy ra từ loại, agent và run.
- Mọi loại thông báo đều được đẩy ngay lập tức, qua một hook chạy sau khi commit.
- Giữ 500 thông báo mỗi người, trong 90 ngày.
- API: gộp theo (loại, đối tượng, ngày theo múi giờ của người xem); lọc; tắt theo loại; đánh dấu đã đọc theo id hoặc nhóm; xoá thông báo đã đọc.
- Migration gỡ escape trong dữ liệu cũ.
- Một lỗi tìm thấy khi E2E: hook publish lên Redis cache, trong khi socket lắng nghe Redis pub/sub, nên không ai nhận được gì. Đã sửa và có test hồi quy.
- Thêm: khi socket kết nối lại, app tự làm mới số đếm và danh sách.

### NT3 + NT4: giao diện (xong, bạn duyệt "Commit" 2026-10-27)
- Trang theo hướng A:
  - nhóm ở bên trái, kèm số chưa đọc;
  - tìm kiếm, lọc theo agent, chỉ chưa đọc;
  - mỗi ngày một mục, việc lặp lại gộp "×N";
  - mỗi dòng có liên kết và menu "Tắt loại này" (có hoàn tác).
- Chuông ở sidebar trên mọi trang: "Needs you" đứng đầu. Mục Notifications có số chưa đọc.
- Toast cho nhóm "Needs you" và "Runs", nút "Open" dẫn tới đúng chỗ.
- Settings: thêm mục "Shown in the app".
- **Khác với Q5:** trên điện thoại, chuông nằm ở đầu menu (không nằm trên thanh trên cùng của từng trang); mục Notifications trong menu có số chưa đọc.
- **Sau đó (2026-10-28, bạn yêu cầu):** chuông và "Showing" (chọn space) chuyển từ sidebar lên header của mọi trang, góc phải, cả trên điện thoại (`AppNavbar`).
- E2E trên tài khoản demo đã thao tác thật đủ các bước, kể cả bước realtime từ beat task thật. Không có lỗi console.
- Axe sạch ở 1440 / 390 px, sáng / tối.
- Chấm lại: **36 / 40** (trước đó 12).
