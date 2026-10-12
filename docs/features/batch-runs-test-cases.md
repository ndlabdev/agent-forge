# Batch runs và bộ chọn tool — bộ test case

> Thiết kế và các phase: [`BATCH_RUN_PLAN.md`](../BATCH_RUN_PLAN.md) · Tài liệu tính năng: [`batch-runs.md`](batch-runs.md) · Chạy ngày 2026-10-12.
> Tài khoản `longdang0412@gmail.com` (gói Pro) · model `gemini-3.5-flash-lite` · stack dev (`docker compose`).
> Thao tác của người dùng (nhập task, tải file, bấm Start / Cancel / Resume / Retry / Export / Delete) làm **trên giao diện bằng Playwright**;
> kết quả kiểm bằng DB, API và nội dung file tải về. Dữ liệu test **được giữ lại** để xem, trừ batch dùng cho ca xóa.
>
> Ký hiệu: ✅ đạt · ⚠️ đạt có ghi chú · 🐞 lỗi tìm thấy khi test (đã sửa).

## Tổng kết

| Nhóm | Số ca | Kết quả |
|---|---|---|
| T — test tự động | 5 | ✅ 5 |
| L — batch dạng danh sách | 9 | ✅ 9 |
| CAP, C — giới hạn số batch, hủy | 6 | ✅ 6 |
| F, P — đọc file | 12 | ✅ 12 |
| TM — mẫu câu lệnh | 7 | ✅ 6 · 🐞 1 |
| R, E — chạy từ bảng, xuất file | 10 | ✅ 10 |
| ST — agent có output schema | 4 | ✅ 3 · 🐞 1 |
| MS — agent nhiều bước | 4 | ✅ 4 |
| S, RT, D — dừng / tiếp tục, chạy lại, xóa | 15 | ✅ 13 · ⚠️ 2 |
| SEC — quyền truy cập, giới hạn, từ chối | 16 | ✅ 15 · ⚠️ 1 |
| RL — giới hạn tần suất | 1 | ✅ 1 |
| REG — không làm hỏng run thường | 4 | ✅ 4 |
| K — sự cố worker | 5 | ✅ 5 |
| TP — bộ chọn tool | 6 | ✅ 6 |
| DEV, MET — trang Developers, metrics | 2 | ✅ 2 |
| ERR — lỗi console trình duyệt | 5 | ✅ 5 |

## Dữ liệu để xem lại

| Ở đâu | Cái gì |
|---|---|
| Agent **LangStack · Writer** → Batch | Các batch của nhóm L, C, R, S, K (6, 20, 4, 15, 10 và 30 task) |
| Agent **Contact Extractor (Structured)** → Batch | Batch 2 task của nhóm ST — Export CSV để thấy các cột `output.*` |
| Agent **LangStack · Two-step (entry points)** → Batch | Batch 3 task của nhóm MS |
| Chuông thông báo | Một thông báo "Batch finished" cho mỗi batch; không có thông báo từng task |
| File thử | Nằm trong thư mục tạm của phiên làm việc, không commit: `good.csv` (tiếng Việt, dấu phẩy, nháy kép, ô `=1+1`, ô chứa `{{audience}}`) và 11 file khác |

Chi phí của toàn bộ đợt test: 59 credit (số dư 2.232 → 2.173).

## T. Test tự động

| # | Nội dung | Kết quả |
|---|---|---|
| T1 | Backend `pytest` với Postgres thật (`TEST_PG_URL`), không gồm `test_kb_hybrid_pg.py` | ✅ 954 passed |
| T2 | Backend `pytest` không có Postgres | ✅ 855 passed, 113 skipped |
| T3 | Riêng batch: `test_batch_pg.py`, `test_batch_table.py`, `test_celery_routing.py` | ✅ 64 passed |
| T4 | Frontend ESLint các file đã sửa | ✅ 0 lỗi |
| T5 | Frontend `nuxt typecheck` | ✅ 0 lỗi |

Những gì chỉ test tự động mới chứng minh được (không tạo được trên stack dev): 8 lần phát task song song không tạo run trùng; tín hiệu "run đã xong" tới hai lần chỉ đếm một lần; batch dùng chung giới hạn chạy đồng thời của gói; **hết credit thật** và **agent bị xóa** làm batch dừng; sweeper ghi lại run kết thúc mà không ai báo và đánh lỗi task mất run; broker từ chối thì task chạy lại bằng đúng run cũ; batch 60 task không quá 5 task cùng lúc; người dùng thứ hai nhận 404 ở mọi endpoint; gói Free bị từ chối.

## L. Batch dạng danh sách

| # | Mục tiêu | Bước (trên UI) | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| L1 | Ước tính và bỏ dòng trống | Batch → dán 6 task kèm vài dòng trống → Tasks at once = 3 | "6 tasks · ≈ 6 credits (6 × 1)" | ✅ |
| L2 | Chạy hết | Start Batch | `completed`, 6 thành công, đã đóng | ✅ |
| L3 | Concurrency có hiệu lực | (đo từ thời điểm bắt đầu / kết thúc của các run) | Nhiều nhất 3 run cùng lúc, và đúng là có lúc 3 | ✅ 3 |
| L4 | Tiền | So số dư trước và sau | Trừ đúng 6 credit | ✅ |
| L5 | Một thông báo cho cả batch | Xem bảng `notifications` theo từng run | 0 thông báo gắn với run của batch; 1 "Batch finished" | ✅ (71 run của batch trong đợt test: 0 thông báo; 10 batch: 10 thông báo) |
| L6 | Run thuộc batch | — | 6 run, mỗi run mang `batch_id` | ✅ |
| L7 | Trang kết quả | — | Trạng thái `completed`; 6 dòng task, mỗi dòng là link sang run | ✅ |
| L8 | Quá 500 task | Dán 501 dòng | Báo "the most is 500"; nút Start khóa | ✅ |
| L9 | Concurrency vượt gói | Tasks at once = 6 (Pro tối đa 5) | Nút Start khóa | ✅ |

## CAP, C. Số batch đang chạy và hủy

| # | Mục tiêu | Bước | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| CAP1 | Tối đa 2 batch đang chạy | Khi đã có 2 batch mở, gọi API tạo batch thứ ba | 409 `TOO_MANY_BATCHES`, thông báo nêu số batch | ✅ |
| C1 | Hủy giữa chừng | Batch 20 task, 2 cùng lúc → Cancel sau 3 task | `cancelled`; thành công + lỗi + hủy = 20; đã đóng | ✅ 4 + 0 + 16 |
| C2 | Task đã hủy không chạy | — | Số run = số task đã xong | ✅ 4 run |
| C3 | Sweeper không làm sống lại task đã hủy | Chờ hơn một chu kỳ sweeper (70 giây) | Số run không đổi | ✅ |
| C4 | Giao diện sau khi hủy | — | Không còn nút Cancel; có nút Delete | ✅ |
| C5 | Hủy lần hai | API | 400 `BATCH_ALREADY_DONE` | ✅ |

## F, P. Đọc file (trong trình duyệt)

| # | File | Kỳ vọng | Kết quả |
|---|---|---|---|
| F1 | Chỉ có dòng tiêu đề | "needs a header row and at least one row"; không nạp gì; Start khóa | ✅ |
| F2 | 501 dòng | "501 rows; the most is 500" | ✅ |
| F3 | 31 cột | "31 columns; the most is 30" | ✅ |
| F4 | Tên cột `pro-duct` | "can't be used" | ✅ |
| F5 | Hai cột trùng tên | "same name" | ✅ |
| F6 | Một ô 5.001 ký tự | "longer than 5000 characters" | ✅ |
| F7 | Một dòng thừa giá trị | "more values than there are columns" | ✅ |
| F8 | File 2,2 MB | "the most is 2 MB" | ✅ |
| P1 | Phân cách bằng `;` | Đọc đúng 2 cột, 2 dòng | ✅ |
| P2 | Phân cách bằng tab | Đọc đúng 2 cột, 3 dòng | ✅ |
| P3 | File có BOM ở đầu | Tên cột đầu không dính BOM | ✅ |
| P4 | Tiêu đề tiếng Việt, ô có dấu phẩy và nháy kép | 3 cột `sản phẩm`, `audience`, `note`; 4 dòng | ✅ |

## TM. Mẫu câu lệnh

| # | Mục tiêu | Bước | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| TM1 | Mẫu tự khởi đầu bằng cột đầu tiên | Chọn file A rồi chọn file B | Mẫu đổi theo cột đầu của file B | 🐞 Mẫu giữ `{{name}}` của file trước — tức trỏ tới cột không có trong file mới. Đã sửa: mẫu tự điền thì đổi theo file mới |
| TM1b | Không ghi đè mẫu người dùng tự viết | Viết mẫu riêng rồi chọn file khác | Mẫu giữ nguyên; cột không có được nêu tên | ✅ |
| TM2 | Mẫu không dùng cột nào | Gõ "Describe the product" | "uses no column"; Start khóa | ✅ |
| TM3 | Cột không tồn tại | Gõ `{{colour}}` | "{{colour}} is not a column of the file" | ✅ |
| TM4 | Bấm thẻ cột để chèn | Bấm `{{sản phẩm}}`, gõ " to ", bấm `{{audience}}` | Mẫu thành "Write one sentence selling {{sản phẩm}} to {{audience}}" | ✅ |
| TM5 | Xem trước | — | 3 task đầu đã ghép đúng | ✅ |
| TM6 | Ước tính | — | "4 tasks · ≈ 4 credits (4 × 1)" | ✅ |

## R, E. Chạy từ bảng và xuất file

| # | Mục tiêu | Kỳ vọng | Kết quả |
|---|---|---|---|
| R1 | Chạy 4 dòng | `completed`, 4 thành công | ✅ |
| R2 | **Ô không bao giờ được đọc như placeholder** | Dòng có ô `Ghế {{audience}}` → task là "…selling Ghế {{audience}} to office teams" (không thay lần hai) | ✅ |
| R3 | Dòng gốc được lưu cùng task | `data` = `{sản phẩm, audience, note}` của dòng | ✅ |
| R4 | Trang kết quả hiện mẫu | Có dòng "Template: …" | ✅ |
| E1 | Export CSV | File `batch-<8 ký tự id>.csv`, có BOM UTF-8 | ✅ |
| E2 | Cột | `sản phẩm, audience, note, status, result, error`; 4 dòng | ✅ |
| E3 | **Chống chèn công thức** | Ô `=1+1` do người dùng cấp được ghi thành `'=1+1` | ✅ |
| E4 | Dấu phẩy, nháy kép | `Desk, large` và `says "hi"` còn nguyên; dòng nào cũng có kết quả | ✅ |
| E5 | Không ô nào mở đầu một công thức | Quét mọi ô của file | ✅ |
| E6 | Export JSON | 4 item, mỗi item có dòng gốc, task, kết quả | ✅ |

## ST. Agent có output schema

| # | Mục tiêu | Kỳ vọng | Kết quả |
|---|---|---|---|
| ST1 | Tạo batch từ bảng qua API | 201 | ✅ |
| ST2 | Mỗi trường của schema một cột | `output.company`, `output.email`, `output.name`, `output.phone` | ✅ |
| ST3 | Giá trị nằm đúng cột | `anna@example.com` / `Anna Tran`; `minh.le@example.org` / `Minh Le` | ✅ |
| ST4 | Số điện thoại bắt đầu bằng `+` | Không thể chạy như công thức | 🐞 An toàn, nhưng số `+84 90 123 4567` bị ghi thành `'+84 90 123 4567` — sai dữ liệu. Đã sửa: số thuần và số điện thoại (dấu, rồi chỉ chữ số, khoảng trắng, chấm, ngoặc) đi qua nguyên vẹn; `-2+3`, `+SUM(1)`, `-A1`… vẫn thành chữ. 16 ca test mới |

## MS. Agent nhiều bước

| # | Mục tiêu | Kỳ vọng | Kết quả |
|---|---|---|---|
| MS1 | Ước tính qua API cho 3 task | 2 credit mỗi task (2 bước × 1), tổng 6, `model = "steps"` | ✅ |
| MS2 | Form hiện đúng và chạy hết | "3 tasks · ≈ 6 credits (3 × 2)"; `completed`, 3 thành công | ✅ |
| MS3 | Tiền thật khớp ước tính | Trừ đúng 6 credit | ✅ |
| MS4 | Mỗi task là một run nhiều bước | 3 run `mode = pipeline`, mỗi run có 2 run con | ✅ |

## S, RT, D. Dừng / tiếp tục, chạy lại, xóa

| # | Mục tiêu | Bước | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| S1 | Batch đã dừng thì đứng yên | Batch 6 task, 1 cùng lúc; sau task đầu đặt `stopped` / `insufficient_credits` **bằng tay trong DB**; chờ qua một chu kỳ sweeper | Vẫn `stopped`, 0 task đang chạy, task còn lại `pending` | ⚠️ Đạt. Trạng thái dừng được đặt bằng tay: tài khoản còn hơn 2.000 credit nên không tự hết được. Việc hết credit thật làm batch dừng được kiểm bằng test tự động |
| S2 | Trang nói lý do | — | "It ran out of credits. The remaining tasks were not run." và nút Resume | ✅ |
| S3 | Resume | Bấm Resume | Chạy nốt: 6 thành công; không quá 1 task cùng lúc | ✅ |
| S4 | Không task nào chạy hai lần | — | 6 run cho 6 task | ✅ |
| S5 | Resume batch đã xong | API | 400 `BATCH_NOT_STOPPED` | ✅ |
| RT1 | Không có gì để chạy lại | API retry trên batch không có task lỗi | 400 `NOTHING_TO_RETRY` | ✅ |
| RT2 | Lọc task lỗi | Đánh dấu 1 task lỗi **bằng tay trong DB**; lọc "Failed" | 1 dòng, có thông báo lỗi | ⚠️ Đạt. Task lỗi được tạo bằng tay: model không lỗi theo yêu cầu |
| RT3 | Hộp xác nhận | Bấm "Retry failed (1)" | Nói rõ 1 task sẽ chạy lại và có tính tiền | ✅ |
| RT4 | Chạy lại bằng run mới | Bấm Run again | `completed` 6 / 0; task có run mới, lần thử = 1 | ✅ |
| RT5 | Tiền và lịch sử | — | Trừ đúng 1 credit; 7 run, run cũ còn | ✅ |
| RT6 | Hết việc thì hết nút | — | Không còn nút Retry | ✅ |
| D1 | Xóa | Bấm thùng rác → Delete | Batch và các task biến mất | ✅ |
| D2 | Run ở lại | — | Run cũ còn trong lịch sử, không còn gắn batch | ✅ |
| D3 | Trang sau khi xóa | — | Quay về form tạo batch | ✅ |
| D4 | Gọi lại batch đã xóa | API | 404 | ✅ |

## SEC. Quyền truy cập, giới hạn, từ chối

| # | Mục tiêu | Kỳ vọng | Kết quả |
|---|---|---|---|
| SEC1 | Không đăng nhập | Cả 8 endpoint trả 401; batch không bị đụng tới | ✅ |
| SEC2 | Id batch không phải của mình | 404 ở cả 7 endpoint theo id | ✅ |
| SEC3 | Batch thật của tài khoản khác | 404 ở mọi endpoint, batch còn nguyên | ⚠️ DB dev không có batch nào của tài khoản khác để thử trực tiếp. Được kiểm bằng test tự động: người dùng thứ hai, từng endpoint |
| SEC4 | 501 task | 422 | ✅ |
| SEC5 | Concurrency 11 | 422 | ✅ |
| SEC6 | Concurrency 6 trên gói Pro | 400 `CONCURRENCY_TOO_HIGH` | ✅ |
| SEC7 | Task 10.001 ký tự | 422 | ✅ |
| SEC8 | Ô 5.001 ký tự | 422 | ✅ |
| SEC9 | Mẫu dùng cột không có | 422 | ✅ |
| SEC10 | Gửi cả danh sách lẫn bảng | 422 | ✅ |
| SEC11 | Tên cột có dấu câu (`a;drop table`) | 422 | ✅ |
| SEC12 | Agent bật duyệt tool | 400 `BATCH_NEEDS_NO_APPROVAL` | ✅ |
| SEC13 | Agent có bước chờ duyệt | 400 `BATCH_NEEDS_NO_APPROVAL` | ✅ |
| SEC14 | Request bị từ chối không để lại gì | Số batch không đổi | ✅ |
| SEC15 | Agent có tool hành động ra ngoài | Hộp xác nhận hiện trước; bấm Cancel thì không batch nào được tạo | ✅ |
| RL1 | Giới hạn tần suất tạo batch | 7 lần liên tiếp: 5 lần đầu được xử lý, lần 6 và 7 nhận 429 | ✅ |

## REG. Run thường không bị ảnh hưởng

Mọi run giờ đi qua một bước "báo cho batch" khi kết thúc, nên cần chắc rằng run không thuộc batch vẫn như cũ.

| # | Mục tiêu | Kỳ vọng | Kết quả |
|---|---|---|---|
| REG1 | Run thường | `success`, 1 credit, không có `batch_id`, **vẫn có thông báo riêng** | ✅ |
| REG2 | Run của agent nhiều bước | `success`, 2 credit | ✅ |
| REG3 | Ước tính của Evals (đã chuyển sang phép tính dùng chung) | 4 credit cho suite 2 case của agent 2 bước | ✅ |
| REG4 | Một lượt chat | `success` | ✅ |

## K. Sự cố worker

| # | Mục tiêu | Bước | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| K1 | Worker chạy run bị kill | Batch 15 task, 3 cùng lúc; `docker kill` worker khi xong 6 task; 8 giây sau bật lại | Batch tự chạy tiếp | ✅ Xong 12 task ngay sau khi worker trở lại; 3 run đang dở lúc bị kill được giao lại và hoàn thành — batch `completed` 15 / 0 |
| K1b | Không task nào có hai run | — | 15 run cho 15 task | ✅ |
| K2 | Worker phát task (maintenance) bị dừng | Batch 10 task; `docker stop` worker-default khi xong 2 task; 25 giây sau bật lại | Khi không có ai phát task, batch đứng yên; bật lại thì chạy tiếp và xong | ✅ Đứng ở 2 / 10 với 0 task đang chạy; sau đó `completed` 10 / 0 |
| K2b | Không task nào có hai run | — | 10 run cho 10 task | ✅ |
| K3 | Run bị mất hẳn sau khi worker bị kill | Batch 30 task của lần thử trước (kill lúc 15:39 UTC): 1 run đang dở không được giao lại | Reaper đánh `timeout` và hoàn credit sau khoảng 65 phút; sweeper ghi task là `timeout`; batch đóng với 29 / 1 | ✅ 16:46:43 reaper đánh run `timeout` ("Run orphaned… reclaimed by the stuck-run reaper") và hoàn 1 credit; 16:47:25 — 42 giây sau — batch `completed` 29 / 1, task ghi `timeout`, thông báo "29 succeeded, 1 failed of 30 tasks". Tổng thời gian chờ: 67 phút |

Ghi chú cho K1 và K3: sau khi bị kill cứng, đa số run đang dở được broker giao lại (K1: cả 3). Thỉnh thoảng một run không được giao lại (K3: 1 trong 3) và phải chờ reaper. Đây là hành vi của mọi run, không riêng batch.

## TP. Bộ chọn tool trong cấu hình agent

| # | Mục tiêu | Kỳ vọng | Kết quả |
|---|---|---|---|
| TP1 | Gọn khi đóng | Khối Tools cao 56 px (trước là 2.730 px); hiện các tool đang chọn và "N/20 selected" | ✅ |
| TP2 | Nhóm và nhãn | 9 nhóm; 9 tool có nhãn "Acts outside", 2 tool "Extra credits" | ✅ |
| TP3 | Tìm kiếm | "slack" ra đúng 1 tool; chuỗi không khớp hiện "No tool matches" | ✅ |
| TP4 | Thêm tool | Thẻ tool xuất hiện, bộ đếm tăng | ✅ |
| TP5 | Giới hạn 20 | Tick hết thì dừng ở 20/20; 11 ô còn lại bị khóa; có dòng giải thích và dòng nhắc "nhiều tool" | ✅ |
| TP6 | Lưu | Bỏ bớt còn 2 tool → Save Agent → DB lưu đúng 2 tool | ✅ (agent thử đã được trả về như cũ) |

## DEV, MET. Trang Developers và metrics

| # | Mục tiêu | Kỳ vọng | Kết quả |
|---|---|---|---|
| DEV1 | Trang Developers liệt kê đúng endpoint batch | Có `/agents/{id}/batch-runs`, `/items`, `/resume`, `/retry`, `/export`; không còn câu "max concurrency 20" | ✅ |
| MET1 | Metrics mới có số liệu | Đọc `/metrics` của hai worker sau các batch ở nhóm K | ✅ Worker chạy run: `batch_items_total{status="success"} 19`; worker maintenance: `batches_ended_total{outcome="completed"} 1`; `batch_sweep_repairs_total 0` ở cả hai. (Bộ đếm về 0 mỗi lần worker khởi động lại — nhóm K đã khởi động lại cả hai.) |

## ERR. Lỗi console trình duyệt

| # | Phạm vi | Kết quả |
|---|---|---|
| ERR1 | Nhóm L, CAP, C | ✅ 0 lỗi |
| ERR2 | Nhóm F, P, TM, R, E | ✅ 0 lỗi |
| ERR3 | Nhóm MS, S, RT, D | ✅ 0 lỗi |
| ERR4 | Nhóm SEC, REG | ✅ 0 lỗi |
| ERR5 | Trang Developers | ✅ 0 lỗi |

## Lỗi tìm thấy trong đợt test này (đã sửa)

| # | Lỗi | Sửa |
|---|---|---|
| 1 | TM1 — chọn file khác thì mẫu vẫn giữ cột tự điền của file trước | Mẫu tự điền đổi theo file mới; mẫu người dùng tự viết thì giữ |
| 2 | ST4 — số điện thoại và số âm bị thêm `'` khi xuất CSV | Số thuần và số điện thoại đi qua nguyên vẹn; mọi thứ có thể là công thức vẫn thành chữ |

Một ca báo đỏ do chính bài test, không phải do sản phẩm: REG1 đếm tổng số thông báo để biết có thông báo mới hay không, trong khi hệ thống chỉ giữ 200 thông báo mới nhất nên tổng không tăng. Đã đổi sang kiểm theo từng run (cũng áp cho L5).

## Chưa test

- **Hết credit thật giữa batch** và **task lỗi thật** trên stack dev (S1, RT2 dùng trạng thái đặt bằng tay) — có test tự động.
- **Batch lớn** (hàng trăm task): stack dev không bật model giả; lớn nhất đã chạy thật là 30 task. Có test tự động 60 task.
- **Gói Business** (concurrency tới 10) và **gói Free** trên giao diện — tài khoản test là Pro; có test tự động cho phần từ chối gói Free.
- **Batch của agent thuộc tổ chức** (credit của tổ chức, thành viên khác chạy).
- **PgBouncer**, và model ngoài `gemini-3.5-flash-lite`.
- Metrics mới chưa được đối chiếu trên Prometheus / Grafana (mới đọc thẳng từ `/metrics` của worker), và chưa có dashboard hay cảnh báo cho chúng.
