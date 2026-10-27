# Insights › Alerts — kế hoạch nâng cấp

Ngày 2026-10-27. Bạn yêu cầu: "Nâng cấp / cải tiến trang Insights › Alerts".

Tôi đã đối chiếu trang, API và tác vụ chạy rule với dữ liệu thật của tài khoản chính:
- 6 rule;
- 794 alert;
- 97 thông báo trong app, 96 chưa đọc.

Ảnh "trước" dùng đúng dữ liệu này.

## 1. Hiện trạng

### 1.1 Alert không đáng tin
- **Lỗi đếm chuỗi run lỗi.** `consecutive_failures` xếp run theo `completed_at DESC`. Postgres đặt NULL lên đầu khi xếp giảm dần.
  - Tài khoản có 17 run lỗi cũ (12/2025 đến 2/2026) không có `completed_at`. Chúng luôn đứng đầu danh sách "mới nhất", nên chuỗi lỗi không bao giờ dưới 17.
  - Hậu quả: rule "Consecutive failures (all agents)" bắn **765 lần** kể từ tháng 3, lần nào cũng một câu "is 20". Nó vẫn bắn khi không có run mới nào.
- **Chuyện thật thì không nói ra.** Meeting Summarizer đã **lỗi 1.787 lần liên tiếp kể từ 3/3**, lần thành công cuối là 22/2.
  - Lý do chính: hết quota Anthropic (214 trong 272 run lỗi của 30 ngày qua).
  - Không một alert nào nêu tên agent này, lý do lỗi, hay link tới run.
- **Không có trạng thái "đang báo" hay "đã ổn".** Khi điều kiện còn đúng, rule báo lại sau mỗi cooldown, mãi mãi. Khi sự cố hết, không có báo "đã ổn".
- **Đếm sai loại run:**
  - Run của eval (đo thử) và run con của các bước cũng bị đếm. Một run nhiều bước lỗi bị tính thành hai.
  - Với agent của tổ chức, rule chỉ đếm run của chính người tạo rule, nên lỗi do đồng đội chạy không ai thấy.
- **Tỉ lệ lỗi không cần số run tối thiểu.** 1 run lỗi trên 1 run là 100%, đủ để báo.
- **Chi phí tính bằng USD**, trong khi mọi nơi khác trong app nói bằng credit.

### 1.2 Trang khó dùng
- Ba ô số đầu trang (5 rule bật, 6 rule, 8 alert trong 24 giờ) không trả lời được câu "có gì đang hỏng?".
- Tab History là một bức tường thẻ y hệt nhau. Không có agent, không có run, không có lý do.
- Rule được viết bằng ngôn ngữ của hệ thống: `> 30000ms`, `1440m window`, `>= 3`. Không có câu nào kiểu "Báo khi Price Checker lỗi hơn 10% run trong 30 phút".
- 4 trong 5 rule gắn với một agent cụ thể đang canh agent **không chạy lần nào kể từ tháng 2**. Trang không cho biết điều đó.
- Trang không theo nút "Showing" (Personal / tổ chức) ở sidebar. "All agents" nghĩa là mọi run của bạn, ở mọi không gian.
- Form tạo rule:
  - đơn vị thô (phút, ms, $);
  - không có mẫu sẵn;
  - không cho biết rule sẽ báo bao nhiêu lần.
- Axe báo lỗi tương phản: nút "New Rule" và badge chữ 8px.
- Trên điện thoại, tên rule và điều kiện bị cắt chữ.
- Cảnh báo về credit (sắp hết credit, ngân sách tháng) nằm riêng ở Settings › Usage alerts, tách khỏi trang này.

## 2. Kịch bản

1. **Buổi sáng mở app: có gì đang hỏng không?** Cần biết agent nào, từ khi nào, vì sao, và bấm một lần là tới run lỗi.
2. **Đặt cảnh báo cho một agent quan trọng** mà không phải hiểu "operator" hay "window". Cần thấy trước rule sẽ báo bao nhiêu lần.
3. **Nhận email (hoặc Slack), bấm vào** và tới đúng sự cố.
4. **Sự cố đã hết:** nhận một lần báo "đã ổn", không bị nhắc mãi.
5. **Trong tổ chức:** người quản lý agent nhận cảnh báo cho run của mọi thành viên.
6. **Đang bảo trì:** tạm im một rule trong 1 giờ hoặc 1 ngày.

## 3. Chấm điểm: 11 / 40

| Tiêu chí | Điểm | Vì sao |
|---|---|---|
| Alert đúng (không báo sai, không báo trùng) | 1 | 765 alert do lỗi; không có trạng thái đã ổn |
| Thấy ngay cái gì đang hỏng | 1 | Không có trạng thái "đang báo" |
| Đi tới nguyên nhân (agent, run, lý do) | 1 | "All agents is 20", không có link |
| Tạo rule dễ | 2 | Form thô, không có mẫu, không xem trước |
| Ít nhiễu | 1 | Báo lại mãi, mỗi lần một thông báo |
| Theo không gian / tổ chức | 1 | Bỏ qua nút "Showing"; chỉ đếm run của người tạo rule |
| Thứ bậc thị giác | 2 | Ô số vô nghĩa, lịch sử lặp lại |
| Hoàn thiện (a11y, điện thoại) | 2 | Lỗi tương phản; cắt chữ ở 390 px |

Mục tiêu: ≥ 34.

## 4. Ba hướng (canvas)

Canvas: https://claude.ai/artifact/LzG7QGCdj1LzxNnG899DNi. Có 5 board: khảo sát hiện trạng, A, B, C, và form tạo rule mới dùng chung.

| | A · Sự cố trước | B · Theo agent | C · Hộp thư |
|---|---|---|---|
| Đầu trang | Các sự cố đang mở: agent, từ khi nào, lý do, nút tới run lỗi | Như A, gọn hơn | Danh sách sự cố bên trái, chi tiết bên phải |
| Rule | Bảng rule viết thành câu, mỗi rule có trạng thái và giá trị hiện tại | Ma trận agent × loại cảnh báo; ô trống là chưa canh, bấm để thêm | Tab riêng |
| Lịch sử | Dòng thời gian các sự cố (bắt đầu → đã ổn, kéo dài bao lâu) | Như A | Chính là danh sách bên trái |
| Mạnh ở | K1, K3, K4 | Thấy agent nào chưa có ai canh | Xử lý nhiều sự cố |
| Yếu ở | — | Không đọc được khi có hơn 30 agent | Nặng; sự cố ít thì trang trống |

**Đề xuất: A.** Kèm theo:
- dòng "chưa canh" của B, gợi ý các agent chạy nhiều mà chưa có rule;
- form tạo rule mới chung cho cả ba hướng: mẫu viết thành câu, và xem trước "30 ngày qua rule này sẽ báo bao nhiêu lần".

## 5. Thay đổi backend

| # | Thay đổi | Vì sao |
|---|---|---|
| A1 | Sửa lỗi chuỗi run lỗi: xếp theo `coalesce(completed_at, created_at)` | Lỗi thật, sửa dù chọn hướng nào |
| A2 | **Sự cố.** Rule có trạng thái: Ổn / Đang báo / Chưa có run / Tạm im. Báo một lần khi bắt đầu, nhắc lại theo chu kỳ (mặc định 24 giờ, thay cho cooldown), và báo "đã ổn" khi hết | Hết báo lặp; có kịch bản 4 |
| A3 | Alert mang ngữ cảnh: agent, từ khi nào, lý do phổ biến (`run_reasons`), các run lỗi gần nhất | Kịch bản 1 và 3 |
| A4 | Run được đếm: bỏ run eval và run con của bước; với agent bạn quản lý, đếm run của mọi người | Đúng số; kịch bản 5 |
| A5 | Tỉ lệ lỗi cần ít nhất N run (mặc định 5) | 1/1 không phải sự cố |
| A6 | Thêm "credit / ngày" (theo sổ credit) làm mặc định; "$ chi phí nhà cung cấp / ngày" vẫn giữ cho ai cần | Cả app nói bằng credit; credit tính theo từng run và model, không đổi thẳng từ $ được |
| A7 | Rule thuộc một không gian; "Mọi agent" là mọi agent trong không gian đó; trang theo nút "Showing" | Giống Dashboard, Analytics, Activity |
| A8 | Tạm im: 1 giờ, 1 ngày, hoặc đến khi ổn | Kịch bản 6 |
| A9 | Xem trước: `POST /alerts/rules/preview` chạy rule trên 30 ngày qua | Kịch bản 2 |
| A10 | Mẫu "Agent không chạy": không có run nào trong X giờ (dùng `run_count < 1`) | Bắt được lịch chạy bị đứng |

## 6. Các giai đoạn

| Giai đoạn | Việc | Kiểm thử |
|---|---|---|
| **AL0 — sửa lỗi** | A1, A4, A5; rule không còn báo sai | Test PG + đột biến |
| **AL1 — sự cố** | A2, A3, A8; migration thêm trạng thái và ngữ cảnh | Test PG: bắt đầu → nhắc → đã ổn; tạm im |
| **AL2 — không gian, credit, xem trước** | A6, A7, A9, A10 | Test PG trong tổ chức (thành viên, quản lý) |
| **AL3 — giao diện** | Hướng đã chọn; form mới; trên điện thoại | E2E thao tác thật, axe, 390 px |
| **AL4 — kết thúc** | `docs/features/alerts.md`; ảnh trước / sau, chấm lại; bạn duyệt rồi mới commit giao diện | — |

## 7. Cần bạn quyết định

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q1 | Hướng nào? | **A**, cộng dòng "chưa canh" của B |
| Q2 | 794 alert cũ (765 là do lỗi): gộp thành sự cố, hay xoá những alert do lỗi? | Gộp thành sự cố; không xoá |
| Q3 | Rule chi phí cũ tính bằng $ (Research Agent, ngưỡng $5): giữ nguyên tính bằng $, hay bạn đặt lại thành credit / ngày? | Giữ nguyên; rule mới mặc định dùng credit |
| Q4 | Gộp cảnh báo credit (sắp hết credit, ngân sách tháng) từ Settings vào trang này? | Có, thành một mục "Credits" |
| Q5 | Thêm kênh webhook / Slack (JSON có chữ ký, như callback của webhook)? | Để sau. Giai đoạn này chỉ trong app + email |
| Q6 | Rule trên agent của tổ chức: người quản lý nhận cảnh báo cho run của mọi người? | Có |
| Q7 | Meeting Summarizer: tạm dừng các lịch chạy của nó? (Lịch vẫn đang bật, lỗi vì hết quota) | Hỏi bạn; tôi không tự tắt |

**Bạn chọn "theo phương án đề xuất" (2026-10-27).**
- Q1: hướng A, cộng dòng "chưa ai canh".
- Q2: gộp alert cũ thành sự cố, không xoá.
- Q3: rule cũ giữ nguyên tính bằng $.
- Q4: đưa cảnh báo credit về trang này.
- Q5: webhook để sau.
- Q6: người quản lý agent nhận cảnh báo cho run của mọi người.
- Q7: không tắt lịch chạy của Meeting Summarizer.

## 8. Tiến độ

### AL0: sửa lỗi (xong, 244975e)
- Chuỗi run lỗi xếp theo lúc run kết thúc (hoặc bắt đầu, nếu không có giờ kết thúc).
- Bỏ run của eval và run con khỏi mọi phép đếm.
- Tỉ lệ lỗi cần ít nhất 5 run.
- Đếm run của mọi người trên agent bạn quản lý.

### AL1 + AL2: engine sự cố, không gian, xem trước (xong; b28d6ab, b84d3fe, e20d898)
- Engine nằm ở `core/alerts.py`. Mỗi sự cố bắt đầu, nhắc lại và kết thúc. Rule "mọi agent" mở một sự cố riêng cho mỗi agent.
- Có tạm im theo rule và tắt nhắc theo sự cố.
- Rule thuộc một không gian.
- Thêm "credit / ngày" và "agent ngừng chạy".
- Có phần xem trước 30 ngày, và mục tổng quan (agent chưa ai canh, alert cũ gộp theo rule).
- Migration gộp 794 alert cũ thành 66 sự cố. Đã thử trên bản sao dữ liệu thật, cả downgrade lẫn upgrade.
- Chạy thật trên tài khoản chính, engine mở đúng 2 sự cố:
  - Meeting Summarizer: 1.787 run lỗi liên tiếp kể từ 3/3, lý do hết quota, 8 lịch chạy vẫn bật.
  - Sched · Fails: 5 run lỗi liên tiếp kể từ 14/10. Hệ thống cũ chưa từng báo sự cố này.
- Mỗi sự cố chỉ báo một lần.
- Test:
  - 18 test PG và 5 test mô phỏng;
  - 8 đột biến đều bị bắt;
  - toàn bộ suite: 1805 test đạt.

### AL3 + AL4: giao diện (xong, bạn duyệt "Commit" 2026-10-27)
- Trang theo hướng A: sự cố đang mở trước, rule viết thành câu, lịch sử theo sự cố, mục Credits.
- Form tạo rule theo 6 loại, kèm khung xem trước.
- Trang của rule liệt kê các sự cố của nó.
- Tab Alerts của agent hiện sự cố của agent đó.
- Dashboard hiện "alert đang mở".
- E2E trên tài khoản demo, toàn bộ thao tác thật, không có lỗi console.
- Axe sạch ở 1440 / 390 px, sáng / tối; không cuộn ngang.
- Lỗi tìm thấy và đã sửa:
  - ô số trong form credit làm tròn theo bước (20 thành 21);
  - phần xem trước hiện số cũ khi đổi agent;
  - ô "remind me" không có tên cho trình đọc màn hình;
  - "đang mở từ" sai với rule ngừng chạy.
- Chấm lại: **36 / 40** (trước đó 11).
