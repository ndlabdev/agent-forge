# Playground — rà soát và kế hoạch nâng cấp

> Created: 2026-10-13 · Trạng thái: **ĐỀ XUẤT**, chưa viết code.
> Cách rà soát: đọc toàn bộ code (`PlaygroundTab.vue`, `SandboxStream.vue`, phần sandbox trong `api/v1/runs.py`, `core/engine.py`, `tools/dry_run.py`), rồi chạy thật trên stack dev bằng tài khoản chính: 4 lượt test qua API / WebSocket và 2 lượt trên trình duyệt. Để thử được, tôi đã xóa khóa giới hạn lượt của tài khoản này trong Redis dev ba lần (xem lỗi 4).

## 1. Kết luận ngắn

Playground hiện tại **chạy được ở trường hợp đơn giản nhất** (agent không tool, mạng nhanh) và hỏng hoặc gây hiểu lầm ở hầu hết các trường hợp còn lại. Gốc rễ là một quyết định kiến trúc: lượt test **không phải là một run thật** — nó chạy ngay trong tiến trình API với một `Run` giả không có trong DB. Mọi thứ engine cần ghi theo run (duyệt tool, artifact, giao việc cho agent khác) đều vỡ, và mọi thứ một run thật có sẵn (phát lại sự kiện, nút dừng, số liệu, trace) đều thiếu.

Về sản phẩm, Playground chưa làm được việc duy nhất làm nó khác với tab Run: **thử một thay đổi trước khi lưu**. Sửa prompt ở đây xong không có nút nào để lưu lại, không so được với bản đang dùng, và kết quả test không đại diện cho agent thật (model khác, giới hạn khác, tool bị bỏ lặng lẽ).

Đề xuất: **không vá từng chỗ mà đổi nền** — lượt test là một run thật chạy trên worker, đánh dấu là "playground", tool có tác dụng phụ chạy ở chế độ thử (cơ chế đã có sẵn cho Auto-Optimize). Sau đó mới dựng trải nghiệm "sửa nháp → thử → so sánh → áp dụng".

## 2. Những gì tìm thấy

Ký hiệu: 🔴 hỏng / rủi ro thật · 🟠 gây hiểu lầm · 🟡 thiếu. "Đã thử" = tái hiện được trên stack dev; "đọc code" = suy ra từ code, chưa chạy.

### 2.1 Lỗi

| # | Mức | Vấn đề | Bằng chứng |
|---|---|---|---|
| 1 | 🔴 | **Agent bật "hỏi trước khi dùng tool" làm lượt test sập** ngay khi gọi tool đó. Engine tạo yêu cầu duyệt cho một run không có trong DB → lỗi khóa ngoại. Người dùng thấy câu báo sai: "Request to AI provider timed out". | Đã thử (agent Data Analyst, `web_search`) |
| 2 | 🔴 | **Kết nối chậm là mất hết kết quả.** Sự kiện được phát thẳng qua Redis pub/sub, không ghi lại để phát lại. Client nối WebSocket trễ 6 giây: không nhận được gì, màn hình treo ở "Running…" tới 90 giây. Ngay cả nối tức thì cũng mất sự kiện đầu tiên. | Đã thử |
| 3 | 🔴 | **Bộ đếm "còn N lượt" hỏng.** Giới hạn lưu dạng sorted set, endpoint đếm lại đọc bằng `GET` → Redis báo WRONGTYPE → 500. Giao diện nuốt lỗi và luôn hiện "3/3 runs remaining"; người dùng chỉ biết hết lượt khi bị từ chối. | Đã thử (log có `WRONGTYPE`) |
| 4 | 🔴 | **Yêu cầu hỏng cũng bị trừ lượt.** Giới hạn được tính trước khi kiểm tra agent: gọi vào agent không tồn tại (404) hay agent có các bước (400) đều mất lượt. Yêu cầu bị từ chối vì hết lượt (429) cũng được ghi thêm, nên càng bấm càng bị khóa lâu. Với 3 lượt/giờ, tôi hết lượt mà chưa chạy được lần nào. | Đã thử (4 lượt bị ghi, 0 lượt chạy) |
| 5 | 🔴 | **"Sandbox" không thật sự là sandbox.** Chỉ chặn 3 tool theo tên (`email_send`, `slack_notify`, `s3_upload`). Vẫn chạy thật: `http_request` (POST đi bất cứ đâu), `github`, `google_sheets`, `database_query`, `file_create`. Vẫn chạy và **tốn tiền của nền tảng mà không trừ credit**: `image_generate`, `text_to_speech`, `deep_research`, `browser`. | Đọc code |
| 6 | 🔴 | **Chạy trong tiến trình API** (`asyncio.create_task`), không qua Celery. Vòng lặp LLM chiếm event loop của API; API khởi động lại là lượt test biến mất không dấu vết; không có giới hạn tổng số lượt chạy cùng lúc. Chi phí model không được ghi ở đâu cả. | Đọc code |
| 7 | 🔴 | **Các tool khác ghi theo run cũng sẽ vỡ như lỗi 1:** `create_artifact` / `update_artifact`, giao việc cho agent khác (collaboration). | Đọc code (cùng khóa ngoại `runs.id`) |
| 8 | 🟠 | **Agent dùng Prompt Library: ô "System Prompt Override" không có tác dụng.** Engine luôn lấy prompt từ template; giao diện không nói gì. | Đọc code |
| 9 | 🟠 | **Tool của người dùng (custom, MCP) bị bỏ lặng lẽ**, trong khi danh sách chọn vẫn hiện chúng. Agent được test với bộ tool khác agent thật mà không ai báo. | Đọc code |
| 10 | 🟠 | **Kết quả không đại diện cho agent thật.** Luôn chạy như gói Free: model bị hạ xuống loại nhẹ, tối đa 5 bước (agent thật mặc định 10), 60 giây, ngân sách $0.10. Prompt chạy tốt ở đây chưa chắc chạy tốt thật, và ngược lại. | Đọc code |
| 11 | 🟠 | **Tên model báo sai.** Sự kiện đầu báo "model rẻ nhất" theo một cách tính (ra `claude-haiku`), engine chọn model theo cách khác (`gemini-3.5-flash-lite` trong các lượt đã chạy). | Đọc code + bảng model; sự kiện đầu luôn bị mất (lỗi 2) nên chưa ai thấy nó |
| 12 | 🟠 | Sửa quá 10 tool thì bị 422 (giới hạn override là 10, agent được có 20 tool). | Đã thử |

### 2.2 Thiếu về trải nghiệm

| # | Vấn đề |
|---|---|
| 13 | 🟡 **Không lưu được thay đổi.** Sửa prompt, thử thấy tốt — phải chép tay sang tab Configuration. |
| 14 | 🟡 **Không so sánh được.** Không biết bản nháp hơn hay kém bản đang dùng trên cùng một câu hỏi. |
| 15 | 🟡 **Kết quả hiện chữ thô** (thấy cả dấu `*` của markdown), trong khi Chat và trang run đã có sẵn phần hiển thị markdown, artifact, nguồn trích dẫn. |
| 16 | 🟡 **Không có số liệu:** model, số bước, token, chi phí, thời gian. Backend có tính và cất vào Redis 10 phút — nhưng không endpoint nào đọc ra. |
| 17 | 🟡 **Bấm "New Test" là mất câu hỏi vừa nhập**, trong khi việc chính ở đây là thử đi thử lại cùng một câu. Không có lịch sử các lượt thử. |
| 18 | 🟡 Không có nút dừng. Không chọn được model. Ô prompt chỉ 4 dòng, ẩn sau "Show overrides". |
| 19 | 🟡 3 lượt mỗi giờ là quá ít để lặp (và tính chung cho mọi agent của tài khoản). |
| 20 | 🟡 Dòng mô tả tab ghi "Iterate on prompts and tools" — đúng là việc cần làm, nhưng giao diện chưa hỗ trợ việc đó. |

### 2.3 Đã kiểm tra, không thấy vấn đề

- Quyền: chỉ chủ agent (hoặc thành viên được giao) bắt đầu được lượt test; WebSocket kiểm tra đúng người đã tạo lượt đó; mã lượt test ngẫu nhiên, có kiểm định dạng.
- Prompt và tool ghi đè không được lưu vào agent (đối tượng được tách khỏi phiên DB trước khi sửa).
- Lỗi trả về người dùng đã được làm sạch, không lộ khóa API hay stack trace.
- Agent có các bước bị từ chối đúng (`NOT_FOR_MULTI_STEP_AGENT`) và tab được ẩn.

## 3. Playground nên là gì

Một câu: **nơi thử một thay đổi của agent trước khi lưu nó.**

Thước đo — một người chưa đọc tài liệu làm được ba việc:

1. Sửa prompt, bấm chạy, đọc kết quả **đúng như agent thật sẽ trả lời**, trong dưới 30 giây.
2. Thấy bản nháp và bản đang dùng trả lời **cùng một câu hỏi** cạnh nhau.
3. Bấm một nút để **áp dụng** bản nháp cho agent (và quay lại được bằng Version History).

Cái gì không phục vụ ba việc này thì không thêm. Chat nhiều lượt đã có tab Chat; chạy hàng loạt đã có Batch và Evals; Playground không lặp lại chúng.

## 4. Thiết kế đề xuất

### 4.1 Nền: lượt test là một run thật

- Tạo một `Run` bình thường với `origin = "playground"` (cột `runs.origin` đã có), giao cho Celery worker như mọi run.
- Engine chạy với `dry_run_tools=True` — cơ chế có sẵn của Auto-Optimize (`tools/dry_run.py`):
  - tool chỉ đọc (tìm web, đọc trang, tính toán, tra knowledge…) **chạy thật**;
  - mọi tool khác — kể cả custom, MCP, và tool mới thêm sau này — giữ nguyên tên và mô tả để model thấy đúng bộ tool, nhưng **trả về kết quả giả** và được ghi rõ trên giao diện là "không thực thi (lượt thử)";
  - không hỏi duyệt, không chạy `deep_research` / `browser` thật.
- Bản nháp (prompt, tool, model) đi kèm run dưới dạng ghi đè, không đụng agent.
- Run playground **không** tính vào thống kê agent, không gửi thông báo, không gọi webhook, không hiện trong danh sách Runs mặc định (cùng cách run của Evals đang được xử lý), và tự xóa sau 7 ngày.

Một thay đổi này xóa các lỗi 1, 2, 5, 6, 7, 9 và cho không các thiếu sót 15, 16, 18 (nút dừng): Playground dùng lại WebSocket có phát lại, dòng thời gian, phần hiển thị kết quả và trang run đã có. Toàn bộ đường chạy sandbox riêng (khoảng 200 dòng) được gỡ.

### 4.2 Kết quả phải đại diện

- Mặc định chạy bằng **model của agent**, số bước và ngân sách của agent, thời gian chờ như run thật.
- Chọn được model khác cho lượt thử (để so model).
- Agent dùng Prompt Library: Playground hiện prompt đã dựng từ template và nói rõ "prompt này quản lý ở Prompt Library"; cho sửa *giá trị biến* của template, không giả vờ cho sửa prompt.

### 4.3 Chi phí — cần bạn quyết định (mục 7.1)

Chạy bằng model thật thì không thể miễn phí vô hạn. Đề xuất một quy tắc duy nhất, dễ nói:

> Lượt thử trên model nhẹ (các model gói Free dùng được): **miễn phí, 30 lượt mỗi ngày**. Trên model khác, hoặc khi hết lượt miễn phí: **trừ credit đúng bằng một run** của model đó.

Giao diện ghi giá ngay trên nút chạy ("Free · 27 left today" hoặc "3 credits"). Bộ đếm dùng đúng cấu trúc Redis của bộ giới hạn, và chỉ trừ lượt khi run thật sự bắt đầu.

### 4.4 Màn hình

```
┌─ Bản nháp ────────────────────────┐ ┌─ Thử ─────────────────────────────────┐
│ Prompt        [● đã sửa] [Xem khác]│ │ Câu hỏi                                │
│ ┌──────────────────────────────┐  │ │ ┌────────────────────────────────────┐ │
│ │ (ô soạn cao, như ở Config)   │  │ │ │                                    │ │
│ └──────────────────────────────┘  │ │ └────────────────────────────────────┘ │
│ Tools   [ToolPicker dùng chung]   │ │ [Dùng câu hỏi gần đây ▾]               │
│ Model   [model của agent ▾]       │ │                                        │
│                                   │ │ [▶ Chạy bản nháp] [⇄ So với bản đang dùng] │
│ [Bỏ thay đổi]  [Áp dụng cho agent]│ │  Free · 27 left today                  │
└───────────────────────────────────┘ ├────────────────────────────────────────┤
                                      │ Kết quả (markdown, artifact, nguồn)     │
                                      │ model · 2 bước · 1.240 token · $0.0004 · 3,1s │
                                      │ ⚠ send_email: không thực thi (lượt thử) │
                                      │ [Mở toàn bộ diễn biến] [Lưu làm Example]│
                                      ├────────────────────────────────────────┤
                                      │ Các lượt thử gần đây (giữ câu hỏi)      │
                                      └────────────────────────────────────────┘
```

- **Câu hỏi được giữ lại** sau mỗi lượt chạy.
- **"Dùng câu hỏi gần đây"**: lấy task từ các run thật của agent — thử trên đúng thứ người dùng thật đã hỏi.
- **"So với bản đang dùng"**: chạy hai run cùng lúc (bản đang lưu và bản nháp), hiện hai kết quả cạnh nhau kèm số liệu. Tốn gấp đôi; nút ghi rõ.
- **"Xem khác"**: so bản nháp với prompt đang lưu, dùng lại phần so từng dòng vừa làm cho Version History (`utils/lineDiff.ts`).
- **"Áp dụng cho agent"**: lưu bản nháp qua đúng API cập nhật agent → tạo một phiên bản; thông báo có nút "Hoàn tác" trỏ về Version History.
- **"Lưu làm Example"**: câu hỏi + câu trả lời tốt thành một Example của agent (tính năng đã có).
- Không còn "Show overrides": bản nháp luôn hiện, vì đó là lý do tab này tồn tại.

### 4.5 Bảo mật và tải

| Mối lo | Xử lý |
|---|---|
| Tác dụng phụ thật từ lượt thử | Danh sách **cho phép** (tool chỉ đọc), không phải danh sách chặn. Tool mới mặc định là chạy giả. |
| Dùng Playground để chạy model đắt miễn phí | Chỉ model nhẹ được miễn phí, có trần mỗi ngày theo tài khoản; còn lại trừ credit như run. |
| Chiếm worker | Run playground tính vào giới hạn chạy đồng thời của gói như mọi run; thêm trần riêng 2 lượt thử cùng lúc mỗi tài khoản. |
| Prompt nháp chứa nội dung độc hại | Đi qua đúng guardrails của agent như run thật. |
| Lộ dữ liệu giữa người dùng | Run thật → dùng nguyên kiểm tra quyền của run và WebSocket của run; bỏ khóa `sandbox:owner` riêng. |
| Rác trong DB | Run playground và các bản ghi con tự xóa sau 7 ngày (tác vụ dọn hằng ngày đã có cho checkpoint). |

## 5. Các phase

Mỗi phase: test tự động → rà soát an toàn / bảo mật / tối ưu → chạy trên trình duyệt bằng tài khoản chính → commit.

| Phase | Việc | Ước lượng | Xong khi |
|---|---|---|---|
| **PG1 — Lượt test là run thật** | `origin="playground"`, ghi đè prompt / tool / model theo run, `dry_run_tools`, loại khỏi thống kê / thông báo / webhook / danh sách Runs, dọn sau 7 ngày. Gỡ đường sandbox cũ và các khóa Redis của nó. Bộ đếm lượt đúng. | 2,5 ngày | Agent có tool cần duyệt, có artifact, có collaboration đều test được. Nối WebSocket trễ 10 giây vẫn nhận đủ. Yêu cầu hỏng không mất lượt. |
| **PG2 — Kết quả đúng và đủ** | Model / giới hạn của agent, chọn model, hiển thị markdown + artifact + nguồn, số liệu, nhãn "không thực thi", nút dừng, giữ câu hỏi, xử lý agent dùng Prompt Library. | 2 ngày | Cùng một câu hỏi, Playground và tab Run cho ra cùng model, cùng số bước tối đa. |
| **PG3 — Sửa nháp và áp dụng** | Bố cục hai cột, ô soạn prompt, ToolPicker dùng chung, đánh dấu đã sửa, xem khác, áp dụng (tạo phiên bản), bỏ thay đổi. | 2 ngày | Sửa prompt → thử → áp dụng → thấy phiên bản mới trong Version History, không rời tab. |
| **PG4 — So sánh và lặp** | So với bản đang dùng (hai run), các lượt thử gần đây, dùng câu hỏi từ run thật, lưu làm Example. | 2 ngày | Hai kết quả cạnh nhau cho cùng câu hỏi, kèm token và thời gian. |
| **PG5 — Chi phí và giới hạn** *(theo quyết định 7.1)* | Quy tắc miễn phí / trừ credit, trần mỗi ngày, trần chạy cùng lúc, giá trên nút. Tài liệu, bộ test case. | 1,5 ngày | Hết lượt miễn phí thì nút đổi sang giá credit; không có đường nào chạy model đắt mà không trừ credit. |

Tổng: **khoảng 10 ngày**. PG1 đứng riêng được và sửa hết các lỗi 🔴; PG1 + PG2 là mức "Playground đáng tin"; PG3 trở đi mới là phần làm nó hữu ích hơn tab Run.

Nếu chưa muốn làm PG1 ngay, có thể vá tạm bốn lỗi nhỏ trong nửa ngày (bộ đếm, trừ lượt sai, giới hạn 10 tool, giữ câu hỏi) — nhưng các lỗi 1, 2, 5, 6, 7 không vá tại chỗ được mà không làm lại đúng những gì PG1 làm.

## 6. Kiểm thử

- **Postgres thật:** run playground không đổi `total_runs` / `success_rate`, không tạo thông báo, không gọi webhook, không hiện trong `GET /runs`; ghi đè không chạm agent; tool ngoài danh sách cho phép không được gọi thật (kiểm bằng tool giả đếm số lần gọi); agent có duyệt tool, artifact, collaboration chạy hết; người khác nhận 404.
- **Bộ đếm:** yêu cầu 404 / 400 / 422 / 429 không trừ lượt; hết lượt miễn phí thì trừ credit đúng giá model.
- **Trình duyệt, tài khoản chính:** ba việc ở mục 3; nối lại giữa chừng; dừng; áp dụng rồi hoàn tác; agent dùng Prompt Library; agent có 20 tool.

## 7. Cần bạn quyết định

1. **Chi phí:** (a) model nhẹ miễn phí 30 lượt/ngày, còn lại trừ credit như run *(đề xuất)*; (b) mọi lượt thử trừ credit như run — đơn giản nhất, không có bề mặt lạm dụng; (c) giữ miễn phí hoàn toàn trên model nhẹ như hiện nay — rẻ nhưng kết quả không đại diện.
2. **Tool có tác dụng phụ trong lượt thử:** chạy giả và ghi rõ *(đề xuất)*, hay cho người dùng bật "chạy thật" từng tool? Tôi không khuyên cho chạy thật: muốn chạy thật đã có tab Run.
3. **Giữ lượt thử bao lâu:** 7 ngày *(đề xuất)*.
4. **Làm tới đâu:** PG1; PG1–PG2; hay tất cả PG1–PG5.

## 8. Không làm trong đợt này

- Chat nhiều lượt trong Playground (đã có tab Chat).
- Chạy một bộ câu hỏi (đã có Evals và Batch) — chỉ so *một* câu hỏi giữa hai bản.
- Playground cho agent có các bước, hoặc thử riêng một bước.
- Đính kèm file trong lượt thử (có thể thêm sau; run thật đã hỗ trợ nên không tốn nhiều).
