# Batch Run — Plan tổ chức lại

> Created: 2026-10-12 · Trạng thái: **XONG** — B1–B5 (2026-10-12). Tài liệu tính năng: [`features/batch-runs.md`](features/batch-runs.md). Quyết định ở mục 7 đã chốt theo đề xuất (concurrency 3 / 5 / 10; từ chối agent cần duyệt; `papaparse`; giữ webhook từng run; làm cả B1–B5).
> Phạm vi: tab Batch của agent — backend (API, worker, hàng đợi, Redis, DB) và frontend.
> Nguồn: đọc `api/v1/batch_runs.py`, `models/batch_run.py`, `schemas/batch_run.py`, `_process_batch` trong `workers/tasks.py`, `workers/celery_app.py`, `workers/loop.py`, và các component `agent/batch/*`.

## 1. Vì sao phải làm lại phần lõi, không chỉ thêm tính năng

Khi đọc code để lên plan, tôi thấy Batch hiện tại có lỗi ở chính cách nó chạy. Thêm "mẫu câu lệnh" lên trên một lõi như vậy là xây trên nền hỏng.

| # | Vấn đề | Bằng chứng | Hệ quả |
|---|---|---|---|
| 1 | **Batch dài hơn 10 phút bị cắt và treo mãi ở `running`.** | Task `process_batch` không khai báo giới hạn thời gian → nhận mặc định 600 giây (đã kiểm tra: `soft_time_limit=None`, mặc định `600`). `run_async` hủy coroutine khi hết giờ. `TimeoutError` không nằm trong `autoretry_for`. | Mỗi run mất 20–60 giây và chạy tuần tự → chỉ khoảng 10–30 task xong. Phần còn lại nằm `pending` vĩnh viễn; không gì dọn hay chạy tiếp. Giao diện cho nhập 500 task. |
| 2 | **Tham số Concurrency không có tác dụng.** | `_process_batch` chạy `for item in items` tuần tự; cột `concurrency` được lưu nhưng không ai đọc. | Người dùng chọn 20, thực tế là 1. |
| 3 | **Chờ kết quả bằng pub/sub có khe hở.** | Run được đưa vào hàng đợi *trước* khi subscribe kênh Redis. Run kết thúc sớm (agent đã xóa, hết credit…) phát `done` trước khi có người nghe. | Mỗi task như vậy chờ hết 150 giây rồi mới sang task sau. |
| 4 | **Hủy batch đếm sai.** | API đổi các item `pending` thành `cancelled`, nhưng worker giữ danh sách item trong bộ nhớ và chỉ kiểm tra hủy mỗi 10 item. | Tới 9 item "đã hủy" vẫn chạy và bị ghi đè thành `success`; tổng các bộ đếm vượt tổng số task. |
| 5 | **Không tự phục hồi.** | Không có sweeper cho batch. Worker chết → item đang chạy kẹt ở `running`, batch kẹt ở `running`. | Phải sửa tay trong DB. |
| 6 | **Bỏ qua giới hạn chạy đồng thời của gói.** | Worker tự tạo `Run` rồi `run_agent.delay`, không qua bước kiểm tra của API. | Hiện vô hại vì chạy tuần tự; sẽ thành vấn đề ngay khi sửa lỗi 2. |
| 7 | **Ước tính credit sai với agent nhiều bước.** | `credit_cost × số task` dùng giá model của chính agent. | Agent nhiều bước tốn bằng tổng các bước cho mỗi task; số hiển thị thấp hơn thật. |
| 8 | **Agent có bước chờ duyệt / tool cần duyệt.** | Run tạm dừng chờ người; batch chờ tới hết giờ rồi ghi item là `timeout`, trong khi run vẫn đang chờ. | Trạng thái sai; 500 task = 500 yêu cầu duyệt. |
| 9 | **API chi tiết trả toàn bộ item kèm kết quả đầy đủ.** | `GET /batch-runs/{id}` không phân trang, không cắt kết quả. | 500 kết quả dài trong một phản hồi, tải lại nhiều lần khi đang chạy. |
| 10 | **Mỗi task của batch gửi một thông báo.** | Run của batch kết thúc như run thường. | 500 thông báo cho một batch. |
| 11 | "CSV" chỉ là cắt theo dòng. | `content.split('\n')` ở client. | Dòng tiêu đề thành một task; ô có xuống dòng bị vỡ; không dùng được cột. |

Lỗi 1–5 có từ trước các thay đổi gần đây. Các lần thử trước (2–3 task) không chạm tới chúng.

## 2. Thiết kế mới

### 2.1 Nguyên tắc

1. **Postgres là hàng đợi gốc của batch**; Celery chỉ chở id. Không task nào sống lâu hơn vài giây để "trông" một batch.
2. **Chạy theo sự kiện:** một run xong thì kéo item kế tiếp. Không chờ pub/sub, không polling.
3. **Mỗi lúc chỉ đưa vào hàng đợi đúng số run được phép chạy**, không đẩy cả 500 một lần — hàng đợi `agent_runs` là FIFO dùng chung cho mọi người dùng.
4. **Mọi bước lặp lại được** (task giao trùng, worker chết giữa chừng) mà không tạo run thứ hai hay trừ tiền hai lần.
5. **Server không bao giờ đọc file của người dùng.** Client tách CSV; server chỉ nhận JSON đã có giới hạn kích thước.

### 2.2 Luồng

```
POST /agents/{id}/batch-runs
   kiểm tra quyền, giới hạn, credit ── ghi batch + items (pending) ── enqueue advance_batch

advance_batch(batch_id)            ← task ngắn (< 1 giây), hàng đợi maintenance
   khóa dòng batch (FOR UPDATE)
   slots = min(concurrency của batch, giới hạn gói − run đang chạy của user) − item đang chạy
   nhận `slots` item: UPDATE … WHERE id IN (SELECT … FOR UPDATE SKIP LOCKED) → running
   tạo Run (id cố định theo item + lần thử, runs.batch_id) ── enqueue run_agent
   không còn pending và running → kết thúc batch, gửi MỘT thông báo

run_agent(run_id)                  ← như mọi run; không biết gì về batch
   … _finish_run: run thuộc batch → cập nhật item + bộ đếm (một giao dịch) → enqueue advance_batch

sweep_batches                      ← beat, mỗi 60 giây (lưới an toàn)
   item running mà run đã kết thúc → ghi kết quả        (hook bị lỡ)
   item running mà run không còn / kẹt quá hạn → thử lại hoặc ghi lỗi
   batch running còn pending mà không có gì đang chạy → advance_batch   (task bị mất)
```

### 2.3 Dữ liệu (một migration, chỉ thêm)

| Bảng | Thêm | Ghi chú |
|---|---|---|
| `batch_runs` | `task_template` (Text, NULL) | NULL = chế độ đơn giản (mỗi dòng một task). |
| | `columns` (JSONB, NULL) | Tên cột theo thứ tự, để xuất CSV. |
| | `stop_reason` (String 40, NULL) | Lý do dừng sớm: `insufficient_credits`, `cancelled`. |
| | trạng thái mới `stopped` | Dừng, còn item `pending`, tiếp tục được. |
| `batch_run_items` | `data` (JSONB, NULL) | Giá trị từng cột của dòng. |
| | `attempt` (SmallInt, 0) | Lần chạy lại. |
| | chỉ mục `(batch_id, status)` | Cho câu nhận item và sweeper. |
| `runs` | `batch_id` (String, NULL, FK SET NULL) + chỉ mục riêng phần | Để `_finish_run` biết run thuộc batch (tắt thông báo, gọi hook) và để lọc ở danh sách Runs. |

`batch_run_items.task` vẫn lưu **câu lệnh đã ghép xong** — cái gì đã chạy thì xem lại được đúng như thế.

### 2.4 Mẫu câu lệnh và cột

- Người dùng tải CSV có dòng tiêu đề, viết một mẫu dùng `{{tên_cột}}`. Cú pháp trùng với `{{input}}` của agent nhiều bước.
- **Ghép ở server**, một lượt thay thế duy nhất (cùng kỹ thuật `_resolve_template` hiện có): giá trị của một ô chứa `{{cột_khác}}` không được thay tiếp.
- Mẫu nhắc tới cột không tồn tại → 422, không tạo gì.
- Xem trước 3 dòng đầu trên giao diện trước khi chạy (ghép ở client chỉ để xem; server là nơi quyết định).
- Chế độ "mỗi dòng một task" giữ nguyên.

### 2.5 Giới hạn

| Thứ | Giới hạn | Lý do |
|---|---|---|
| Số dòng mỗi batch | 500 (giữ) | |
| Số cột | 30 | |
| Độ dài tên cột | 64, chỉ chữ, số, `_`, khoảng trắng | Dùng trong `{{…}}`. |
| Độ dài một ô | 5.000 ký tự | |
| Câu lệnh sau khi ghép | 10.000 ký tự (giữ) | Vượt → 422 nêu số dòng. |
| Kích thước request | 5 MB cho endpoint này (toàn cục đang là 10 MB) | |
| Concurrency | mặc định 3; tối đa 5 (Pro), 10 (Business) | Worker hiện có 16 luồng chạy run cho *mọi* người dùng. Giá trị 20 hiện tại chưa từng có hiệu lực. |
| Batch đang chạy mỗi người | 2 | Chặn một người chiếm hàng đợi. |
| Tạo batch | 5 lần/phút (giữ); chạy lại / tiếp tục: 10 lần/phút | |

Run của batch **tính vào giới hạn chạy đồng thời của gói** (Pro 10, Business 100): `advance_batch` chỉ nhận số item vừa với chỗ còn trống. Người dùng đang chạy tay thì batch chậm lại, không ngược lại.

### 2.6 Tiền

- **Ước tính đúng:** agent thường = giá model; agent nhiều bước = tổng giá các bước (đã có sẵn phép tính này ở Evals — đưa ra dùng chung). Bước dùng key riêng tính 0.
- **Kiểm tra trước:** đủ credit cho cả batch theo ước tính (giữ như hiện nay, với con số đúng).
- **Hết credit giữa chừng:** run đầu tiên lỗi vì thiếu credit → batch chuyển `stopped` (`insufficient_credits`), các item còn lại giữ `pending`, **không** chạy tiếp để rồi lỗi hàng loạt. Nạp thêm rồi bấm Resume.
- **Chạy lại item lỗi:** chỉ các item `error` / `timeout`; mỗi lần chạy lại là một run mới và trả tiền như thường. Giao diện ghi rõ số credit trước khi xác nhận.
- Không có đường nào tạo hai run cho cùng một (item, lần thử): id run = `uuid5(item_id, attempt)`.

### 2.7 Kết quả và xuất file

- `GET /batch-runs/{id}`: chỉ thông tin batch và bộ đếm (nhẹ — dùng để tải lại khi đang chạy).
- `GET /batch-runs/{id}/items?cursor=&limit=100&status=`: phân trang, kết quả cắt 300 ký tự. Kết quả đầy đủ xem ở trang run hoặc trong file xuất.
- `GET /batch-runs/{id}/export?format=csv|json`: phát theo luồng (không dựng cả file trong bộ nhớ). CSV gồm các cột gốc + `status`, `result`, `error`; BOM UTF-8 để Excel mở đúng tiếng Việt. Agent có output schema: mỗi trường cấp một thành một cột.
- `DELETE /batch-runs/{id}`: xóa batch và dữ liệu các dòng (run của nó vẫn còn trong lịch sử Runs).

## 3. Worker, hàng đợi, Redis, DB — tính toán

### 3.1 Hàng đợi

| Task | Hàng đợi | Worker | Thời lượng | Giới hạn thời gian |
|---|---|---|---|---|
| `advance_batch` | `maintenance` | `worker-default` (prefork, 2 tiến trình) | vài chục ms | soft 30 s / hard 45 s |
| `sweep_batches` (beat 60 s) | `maintenance` | như trên | < 1 s ở quy mô hiện tại | soft 55 s; khóa Redis `lock:sweep_batches` (NX, 55 s) như các task beat khác |
| `run_agent` | `agent_runs` | `worker` (threads, 16) | như cũ | như cũ |
| `process_batch` | **xóa** | | | |

Vì sao `advance_batch` không nằm ở `agent_runs`: ở đó nó phải xếp hàng sau các run dài; khi 16 luồng đều bận thì batch không tiến được dù có chỗ trống ngay sau đó.

**Độ sâu hàng đợi:** một batch không bao giờ có quá `concurrency` message trong `agent_runs` (tối đa 10), thay vì 500. Với tối đa 2 batch mỗi người, một người thêm nhiều nhất 20 run đang xếp hàng.

**Sức chứa:** một tiến trình `worker` chạy 16 run cùng lúc cho toàn hệ thống. Batch mặc định 3 chiếm dưới 20%. Nếu sau này nhiều người chạy batch cùng lúc, cách mở rộng là thêm tiến trình `worker` (đã hỗ trợ), không đổi thiết kế. Giá trị mặc định 3 và trần 5/10 là hằng số cấu hình, đổi được không cần migration.

### 3.2 Redis

| Dùng cho | Trước | Sau |
|---|---|---|
| Chờ run xong | Một kết nối pub/sub cho mỗi item, giữ tới 150 giây | **Không dùng** |
| Phối hợp nhận item | — | **Không dùng Redis** — khóa dòng Postgres (`FOR UPDATE` trên batch, `SKIP LOCKED` trên item). Một nguồn sự thật, không có khóa hết hạn giữa chừng. |
| Giới hạn tần suất | `rl:batch:<user>` | giữ, thêm `rl:batch_retry:<user>` |
| Khóa task beat | — | `lock:sweep_batches` |
| Broker | 1 message dài + N message run tuần tự | N message run + khoảng 2N message `advance_batch` rất ngắn |

Redis mất kết nối giữa chừng: không trạng thái nào của batch nằm trong Redis, nên chỉ chậm lại; sweeper kéo tiếp khi broker trở lại.

### 3.3 Postgres

- `advance_batch` là một giao dịch ngắn: khóa một dòng `batch_runs`, đếm, cập nhật tối đa 10 item, chèn tối đa 10 run. Hai `advance_batch` của cùng một batch nối đuôi nhau nhờ khóa dòng; của hai batch khác nhau không đụng nhau.
- Hook trong `_finish_run`: một `UPDATE` item có điều kiện (`WHERE status = 'running'`) + một `UPDATE` bộ đếm, cùng giao dịch → chạy hai lần cũng chỉ đếm một lần.
- Kết nối: `advance_batch` chạy trên `worker-default` (pool 2), không lấy kết nối của pool chạy run. Không thêm pool mới.
- Chỉ mục mới `(batch_id, status)` phục vụ cả câu nhận item lẫn sweeper; `runs.batch_id` là chỉ mục riêng phần (chỉ dòng có giá trị).

### 3.4 Bảng sự cố

| Sự cố | Điều xảy ra |
|---|---|
| Worker chạy run chết giữa một item | Run kẹt → reaper sẵn có đánh `timeout` và hoàn credit → sweeper thấy item `running` có run đã kết thúc → ghi `timeout`, kéo item kế. |
| `advance_batch` bị mất hoặc lỗi | Sweeper gọi lại trong vòng 60 giây. |
| `advance_batch` giao trùng | Khóa dòng + `SKIP LOCKED` → cái thứ hai không nhận được gì. |
| Hook sau run không chạy (worker chết ngay sau khi run xong) | Sweeper đối chiếu item `running` với run đã kết thúc. |
| Tạo run xong nhưng chưa kịp enqueue | Run nằm `pending`; sweeper enqueue lại theo id cố định (không tạo run mới). |
| Hủy khi đang chạy | Item `pending` → `cancelled` trong một câu lệnh; item đang chạy chạy nốt và được đếm đúng; batch thành `cancelled` khi không còn gì chạy. Không item đã hủy nào được chạy. |
| Hết credit | Batch `stopped`, không đốt các item còn lại thành lỗi. |
| Agent bị xóa giữa batch | Run lỗi nhanh "agent has been deleted" → batch `stopped` (cùng cơ chế: lỗi không thể tự hết thì dừng, không chạy tiếp). |
| Deploy giữa batch | Run đang chạy theo cơ chế tắt worker hiện có; phần còn lại sweeper kéo tiếp. Không trạng thái nào nằm trong bộ nhớ worker. |

## 4. Bảo mật

| Mối nguy | Biện pháp |
|---|---|
| Xem hoặc điều khiển batch của người khác | Mọi endpoint lọc theo `user_id`; không tìm thấy và không có quyền đều trả 404. Tạo batch qua `get_owned_agent` (đã gồm quyền theo tổ chức). Test riêng cho từng endpoint với người dùng thứ hai. |
| **Chèn công thức vào CSV** (ô bắt đầu bằng `=`, `+`, `-`, `@`, tab, CR chạy lệnh khi mở bằng Excel) — kết quả do model viết, dữ liệu do người ngoài cung cấp | Khi xuất CSV, ô bắt đầu bằng các ký tự đó được thêm `'` phía trước. Có test với các payload điển hình. |
| Chèn placeholder qua dữ liệu | Ghép một lượt; giá trị ô không bao giờ được diễn giải lại. |
| **Prompt injection qua dữ liệu hàng loạt** — một dòng CSV chứa chỉ dẫn độc hại, agent lại có tool hành động ra ngoài (gửi email, HTTP…) | Không chặn được bằng kỹ thuật thuần túy; giảm thiểu: (1) agent có tool "Acts outside" → hộp xác nhận nêu rõ "agent này có thể gửi email / gọi HTTP cho mỗi dòng, N dòng"; (2) agent bật duyệt tool hoặc có bước chờ duyệt → **từ chối batch** (400), vì batch chạy không người trông; (3) guardrails sẵn có của agent vẫn áp cho từng run. |
| Làm nghẽn hệ thống | Giới hạn ở 2.5: số dòng, kích thước, concurrency, số batch đang chạy, tần suất. Kiểm tra ở schema trước khi chạm DB. |
| Server đọc file độc hại | Server không nhận file. Client đọc file trong trình duyệt, giới hạn 2 MB, gửi JSON. |
| Lộ dữ liệu qua log | Log chỉ ghi id và số lượng; không ghi nội dung dòng, câu lệnh hay kết quả. |
| Dữ liệu cá nhân trong `batch_run_items.data` | Lưu như `runs.task` hiện nay (văn bản thường). Có `DELETE`; xóa tài khoản hoặc agent thì xóa theo (CASCADE sẵn có). |
| Tải file xuất của người khác | Cùng kiểm tra quyền; `Content-Disposition: attachment`, tên file do server đặt (không lấy từ dữ liệu người dùng). |
| Gói Free dùng lén qua API | Kiểm tra gói ở server cho tạo, chạy lại, tiếp tục (hiện chỉ có ở tạo). |
| Chạy lại để trừ tiền hai lần hoặc nhân đôi run | Id run cố định theo (item, lần thử); chuyển trạng thái bằng `UPDATE … WHERE status = …`. |

## 5. Giao diện

| Phần | Thay đổi |
|---|---|
| Nhập | Hai chế độ: **Danh sách** (mỗi dòng một task, như cũ) và **Bảng + mẫu** (tải CSV → hiện các cột dạng thẻ bấm để chèn `{{cột}}` → ô mẫu → xem trước 3 dòng). |
| Trước khi chạy | Số dòng, ước tính credit (đúng cho agent nhiều bước), cảnh báo nếu agent có tool hành động ra ngoài. |
| Khi chạy | Thanh tiến độ và bộ đếm, tải lại endpoint nhẹ; dừng tải lại khi batch kết thúc. |
| Kết quả | Bảng phân trang, lọc theo trạng thái, kết quả rút gọn, bấm vào mở trang run. |
| Hành động | Cancel, **Retry failed (N)**, **Resume** (khi `stopped`), Export CSV / JSON, Delete. |
| Thông báo | Một thông báo khi batch xong; run của batch không bật pop-up. |

Tách CSV ở client: cần một bộ tách đúng chuẩn (ô có dấu phẩy, xuống dòng, nháy kép). Dự án chưa có thư viện CSV và chưa có khung test frontend → đề xuất thêm `papaparse` (nhỏ, phổ biến) thay vì tự viết.

## 6. Các phase

Mỗi phase kết thúc bằng: test tự động xanh, rà soát an toàn / bảo mật / tối ưu, E2E trên tài khoản chính, rồi mới commit.

| Phase | Việc | Ước lượng | Xong khi |
|---|---|---|---|
| **B1 — Lõi chạy** | Migration; `advance_batch`; hook trong `_finish_run`; `sweep_batches`; xóa `process_batch`; hủy đúng; `runs.batch_id`; một thông báo cho mỗi batch; concurrency thật, tính vào giới hạn gói; từ chối agent cần duyệt. | 2 ngày | Batch 60 task (model giả) chạy hết với concurrency 5; kill worker giữa chừng rồi tự chạy tiếp; hủy giữa chừng đếm đúng; không tạo run trùng khi gọi `advance_batch` song song. |
| **B2 — Tiền** | Ước tính dùng chung cho agent nhiều bước; `stopped` khi hết credit; Resume; Retry failed. | 1 ngày | Hết credit giữa batch → dừng, không item nào lỗi oan; Resume chạy nốt; Retry chỉ chạy item lỗi và trừ đúng tiền. |
| **B3 — Mẫu và cột** | Schema + ghép ở server + giới hạn; API items phân trang; xuất CSV / JSON theo luồng có chống chèn công thức; Delete. | 1,5 ngày | Test ghép (cột thiếu, chèn placeholder, vượt độ dài); test xuất với payload công thức; test quyền cho mọi endpoint. |
| **B4 — Giao diện** | Form hai chế độ, xem trước, bảng kết quả phân trang, các nút hành động, cảnh báo tool. | 1,5 ngày | E2E trên trình duyệt: tải CSV thật → chạy → xuất CSV mở được; Retry; Resume. |
| **B5 — Hoàn thiện** | Metrics (số item theo trạng thái, batch đang chạy, thời gian chờ), tài liệu `docs/features/`, cập nhật trang Developers. | 0,5 ngày | |

Tổng: **khoảng 6,5 ngày**. B1 đứng riêng được và nên làm dù không làm phần còn lại — nó sửa lỗi 1–6.

### Kết quả B1 (2026-10-12)

**Đã làm:** migration `wa1b2a3t4c5h` (+ `wb2r3u4n5n6g`: chỉ mục riêng phần cho item đang chạy); `workers/batch_runner.py` (`advance`, `on_run_ended`, `sweep`); hai task ngắn `advance_batch`, `sweep_batches` ở hàng đợi `maintenance`, beat 60 giây; xóa `process_batch`; `runs.batch_id`; mỗi run của batch báo cho batch khi kết thúc (`tasks._after_run`); một thông báo cho mỗi batch; webhook callback có thêm `batch_id`; API: concurrency mặc định 3 và trần theo gói, tối đa 2 batch đang chạy mỗi người, từ chối agent cần duyệt, hủy nguyên tử. Giao diện: ô "Tasks at once" theo trần của gói, trạng thái `stopped` kèm lý do.

**Test tự động** (`tests/test_batch_pg.py`, 16 ca trên Postgres thật): phát đúng số task được chạy cùng lúc; mỗi run xong kéo task kế; 8 lần `advance` song song không tạo run trùng; một run kết thúc chỉ được đếm một lần; batch dùng chung giới hạn chạy đồng thời của gói; hết credit hoặc agent mất thì batch dừng; sweeper ghi lại run kết thúc mà không ai báo, chạy batch chưa từng được phát, và đánh lỗi task mất run; broker từ chối thì task quay về `pending` và chạy lại bằng đúng run cũ; batch 60 task không bao giờ có quá 5 task đang chạy; các luật của API (trần concurrency, 500 task, agent cần duyệt, 2 batch, người khác, gói Free); hủy giữa chừng.

**Chạy thật trên stack dev** (tài khoản chính, `gemini-3.5-flash-lite`, thao tác trên trình duyệt):

| Thử | Kết quả |
|---|---|
| 12 task, 3 cùng lúc | Xong trong 11 giây; nhiều nhất 3 run chồng nhau; 12 run, 12 credit; **1** thông báo cho cả batch, 0 thông báo từng run. |
| 20 task, 2 cùng lúc, bấm Cancel sau 4 task | 4 thành công + 16 hủy = 20; chỉ 4 run được tạo; batch đóng ngay. |
| 30 task, 3 cùng lúc, `docker kill` worker chạy run khi xong 5 task, rồi bật lại | Batch **tự chạy tiếp**: 24 task còn lại xong sau khi worker trở lại. **1 run đang chạy dở lúc bị kill không được giao lại** và nằm `running`. |

**Giới hạn đã biết, có từ trước và áp cho mọi run, không riêng batch:** một run đang chạy dở khi worker bị kill cứng chỉ được dọn bởi reaper sau khoảng 65 phút (`timeout_at` + 3.900 giây), vì `runs.timeout_at` không tính phần thời gian gia hạn của engine nên reaper phải chờ dư ra. Với batch: task đó giữ một chỗ trong ~65 phút, rồi được ghi `timeout`, hoàn credit, và batch đóng. Các task khác của batch không bị ảnh hưởng nếu còn chỗ trống. Sửa tận gốc là ghi đúng hạn chót của run (kèm phần gia hạn) để reaper dọn trong vài phút — một thay đổi ở vòng đời run nói chung, **đề xuất làm riêng**, không nằm trong plan này.

**Chưa làm được như plan ghi:** thử 60 task với model giả trên stack dev — stack dev không bật `FAKE_LLM_ENABLED`, và tôi không đổi `.env` của bạn. Thay bằng test tự động 60 task (ở trên) và các batch thật 12 / 20 / 30 task. Độ sâu hàng đợi `agent_runs` chưa đo được bằng số: run bắt đầu nhanh hơn chu kỳ đo; chặn trên của nó được chứng minh qua số item `running` (không vượt concurrency).

### Kết quả B2 (2026-10-12)

- `core/run_cost.py`: một phép tính "một lần chạy tốn bao nhiêu credit" dùng chung cho Batch và Evals. Agent nhiều bước = tổng giá các bước và các nhánh song song; bước dùng key riêng tính 0. Số hiển thị và phép kiểm tra credit trước khi chạy giờ là một.
- `POST /batch-runs/{id}/resume`: batch `stopped` chạy tiếp các task còn `pending`, sau khi kiểm tra lại gói, số batch đang chạy và credit cho phần còn lại.
- `POST /batch-runs/{id}/retry`: các task `error` / `timeout` của một batch đã xong (hoặc đã dừng) chạy lại, mỗi task là một run **mới** (lần thử +1) và trả tiền như thường; run cũ ở lại trong lịch sử. Kiểm tra credit cho đúng số task chạy lại.
- Giới hạn tần suất cho hai endpoint mới: 10 lần/phút/người.

Test (3 ca mới, tổng 19): ước tính agent nhiều bước (2 + 5 + 2 = 9 credit mỗi task) khớp với phép kiểm tra trước khi chạy, và bằng 0 khi có key riêng; resume bị từ chối khi thiếu credit cho phần còn lại và chạy nốt khi đủ; retry chỉ chạy task lỗi, bằng run mới, và một tín hiệu muộn từ run cũ không làm sai bộ đếm. Chưa chạy thật trên trình duyệt — các nút Resume / Retry thuộc B4.

### Kết quả B3 (2026-10-12)

- `core/batch_table.py` (hàm thuần, không DB, không file): kiểm tra cột, ghép `{{cột}}` một lượt, các giới hạn ở mục 2.5, và ghi CSV có vô hiệu hóa công thức.
- `POST /agents/{id}/batch-runs` nhận **hoặc** `tasks`, **hoặc** `template` + `columns` + `rows`. Một dòng không dùng được → cả request bị từ chối (422 `INVALID_BATCH_TABLE`, nêu số dòng), không tạo gì.
- `GET /batch-runs/{id}/items?after=&limit=&status=`: phân trang theo vị trí, kết quả cắt 300 ký tự.
- `GET /batch-runs/{id}/export?format=csv|json`: phát theo luồng, đọc từng trang 200 item bằng session riêng. CSV: các cột gốc (hoặc `task`), `status`, `result`, `output.<trường>` cho agent có output schema (theo thứ tự tên), `error`; có BOM UTF-8; tên file do server đặt.
- `DELETE /batch-runs/{id}`: chỉ khi batch không còn chạy; xóa batch và các dòng, run ở lại lịch sử.
- Ước tính nhận `{count}` (không cần gửi cả bảng để hỏi giá).

Test: `tests/test_batch_table.py` (22 ca thuần: ghép, tên cột tiếng Việt, 13 trường hợp bị từ chối kèm lý do, 6 payload công thức, dấu phẩy / nháy / xuống dòng trong ô) và 4 ca API mới trong `test_batch_pg.py` (tạo từ bảng, phân trang và lọc, xuất CSV / JSON với công thức ở cả dữ liệu vào lẫn kết quả của model lẫn trường có cấu trúc, xóa) — mỗi endpoint mới đều có kiểm tra người dùng thứ hai nhận 404. Tổng 938 test backend xanh.

### Kết quả B4 (2026-10-12)

Giao diện tab Batch viết lại: form hai chế độ (`agent/batch/InputForm.vue`), bảng kết quả có hành động (`ResultsTable.vue`), `papaparse 5.5.3` đọc CSV trong trình duyệt. `GET /batch-runs/{id}` không còn trả mọi task kèm kết quả đầy đủ.

Chạy trên trình duyệt, tài khoản chính, model thật:

| Thử | Kết quả |
|---|---|
| Tải CSV 4 dòng × 3 cột (tên tiếng Việt, ô có dấu phẩy, ô có nháy kép, ô `=1+1`) | Đọc đúng 4 dòng, 3 cột; bấm thẻ cột chèn `{{cột}}` vào mẫu; xem trước 3 task đầu; ước tính "≈ 4 credits (4 × 1)". |
| Mẫu dùng cột không tồn tại | Báo "{{colour}} is not a column of the file", nút Start bị khóa. |
| Chạy | 4 task, 4 thành công; trang hiện trạng thái, bộ đếm, danh sách task. |
| Export CSV | File `batch-<id>.csv`, có BOM, đủ cột gốc + `status`, `result`, `error`; ô `=1+1` thành `'=1+1`; ô có dấu phẩy còn nguyên. |
| Retry failed | Một task được đánh dấu lỗi **bằng tay trong DB** để có cái mà chạy lại → nút "Retry failed (1)" → xác nhận → chạy lại bằng run mới (5 run cho 4 task), bộ đếm về 4 / 0. |
| Resume | Batch 6 task bị chuyển `stopped` **bằng tay trong DB** sau task đầu → trang hiện lý do → Resume → chạy nốt 5 task, 6 / 0. |
| Delete | Xóa batch và các dòng; 5 run ở lại lịch sử. |
| Agent có tool hành động ra ngoài | Hộp xác nhận hiện trước khi chạy; không batch nào được tạo khi chưa xác nhận. |
| Agent cần duyệt; concurrency 6 trên gói Pro | Server từ chối 400 với thông báo rõ. |

Ba lỗi tìm thấy khi chạy trên trình duyệt và đã sửa: bộ lọc dùng giá trị rỗng làm component chọn báo lỗi; dòng task không thành link (component không được nhận); sau khi xóa, trang còn gọi lại batch đã xóa (404).

Hai đường "dừng vì hết credit" và "task lỗi thật" chưa xảy ra tự nhiên trên stack dev (tài khoản còn hơn 2.000 credit, model không lỗi) — chúng được kích bằng cách sửa trạng thái trong DB như ghi ở trên, và được kiểm bằng test tự động ở B1 / B2.

### Kết quả B5 (2026-10-12)

- Metrics: `batch_items_total{status}`, `batches_ended_total{outcome}`, `batch_sweep_repairs_total`.
- Tài liệu: `docs/features/batch-runs.md`; `docs/api/reference.md`; trang Developers liệt kê đủ 9 endpoint với đúng hành vi mới (trước đó trang này ghi scope API key `runs:create` cho batch trong khi các endpoint chỉ nhận JWT — đã sửa thành "JWT only").
- **Chưa làm:** dòng nhắc "agent này có webhook, sẽ được gọi N lần" trong form (quyết định 4 có nêu) — cần thêm một truy vấn webhook của agent vào tab; để lại.

### Kiểm thử cho từng tầng

- **Postgres thật** (`TEST_PG_URL`), cùng kiểu với `test_pipeline_exec_pg.py`: nhận item nguyên tử, gọi song song, hook lặp lại, sweeper cho từng dòng của bảng sự cố, hủy, dừng vì credit, chạy lại.
- **API:** giới hạn, quyền (người dùng thứ hai), gói Free, agent cần duyệt.
- **Thuần logic:** ghép mẫu, làm sạch ô CSV.
- **Stack dev thật:** batch 60 task với model giả `loadtest-fake`; `docker kill` worker giữa chừng; đo độ sâu hàng đợi `agent_runs` trong lúc chạy (kỳ vọng không vượt concurrency).
- **Trình duyệt, tài khoản chính:** toàn bộ luồng với model thật, số dòng nhỏ.

## 7. Cần bạn quyết định

1. **Concurrency:** mặc định 3, trần 5 (Pro) / 10 (Business) — hay con số khác? (Hiện giao diện cho tới 20 nhưng thực tế là 1.)
2. **Agent cần người duyệt** (tool approval hoặc bước chờ duyệt): từ chối batch (đề xuất), hay cho chạy và để các yêu cầu duyệt vào hộp duyệt?
3. **Thêm thư viện `papaparse`** ở frontend (đề xuất), hay tự viết bộ tách CSV?
4. **Webhook của agent** (`run.completed`) có bắn cho từng run của batch không? Đề xuất: có, giữ như hiện nay — tích hợp bên ngoài có thể đang dựa vào nó; thông báo trong ứng dụng thì gộp thành một.
5. **Làm tới đâu:** chỉ B1 (sửa lỗi), B1–B2, hay toàn bộ B1–B5?

## 8. Không làm trong đợt này

- Batch theo lịch; nguồn dữ liệu từ Google Sheets / S3.
- Biểu đồ, thống kê riêng cho batch.
- Gộp Batch với Evals.
- Batch qua API key (scope riêng) — làm khi có nhu cầu tích hợp.

## Run on a list (2026-11-24) — the tab made understandable

The user couldn't tell what Batch was for. Rebuilt on direction B1 + "try the
first row" (canvas round 5); the tab is now **Run on a list**.

- One flow in three numbered steps: ① your list — a spreadsheet (the default)
  or lines pasted in, which become a table of one column `input` ② what to do
  with each row — a template, started off with the column that has the most
  text ③ what you get back — your columns plus the agent's answer in new green
  columns (one per field of its output schema, else `answer`).
- **Try the first row**: an ordinary run of row 1, its answer shown in place
  (structured fields, or the text), before running the whole list.
- The results are the same table, filled in: `GET /batch-runs/{id}/items` now
  returns `output` (top-level fields, values cut to 300 characters like
  `result`). The CSV export already had a column per field.
- Notifications: "Your list is done / stopped"; pricing copy says "Run on a list".
- The API (`/agents/{id}/batch-runs` with `tasks`, or `template`/`columns`/`rows`) is unchanged.

**Quality, price, limit (2026-11-24):**
- Rows with nothing in their answer are "Nothing found" (`empty`, "Needs a
  look" filter, CSV); rows empty in the template's columns are kept as
  `skipped` and never run, so the table lines up with yours; "Try 3 rows first".
- Priced by model use: 0.1 credit a row + 1 credit per $0.01 (docs/PRICING.md).
- Up to 2,000 rows; the server caps the cells at 4M characters in all.
- Measured 2026-11-24: 2,000 rows created in 0.3 s and orchestrated at 6 ms a
  row on Postgres (test double runs); 100 real rows on GPT-6 Luna, 5 at once:
  50 s, none failed, 11 credits (10.91 due; the ledger agrees).
