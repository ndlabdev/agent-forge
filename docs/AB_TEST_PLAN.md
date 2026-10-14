# A/B test — phân tích và kế hoạch nâng cấp

> Created: 2026-10-14 · Trạng thái: **A/B test đã gỡ (V4)**. Thay V1–V3 ("So sánh biến thể"), bạn chọn bản nhỏ hơn: **Thử trước khi lưu** — đã làm (2026-10-14), xem [`features/evals.md`](features/evals.md) §6. Bảng so nhiều biến thể cùng lúc: không làm.
> Cách phân tích: đọc toàn bộ đường đi (`api/v1/ab_testing.py`, `models/ab_test.py`, `schemas/ab_test.py`, `_run_ab_test` trong `workers/tasks.py`, `api/admin/ab_tests.py`, 8 component trong `components/agent/ab-test/` và `AbTestTab.vue`), xem dữ liệu dev, và chạy thật trên stack dev một lượt A/B test có biến thể đặt một model không tồn tại.
> Ký hiệu bằng chứng: **[thử]** đã tái hiện · **[code]** suy ra từ code, chưa chạy.

## 1. Kết luận

A/B test được làm cẩn thận ở vài chỗ khó: biến thể không bao giờ ghi đè agent thật, giữ credit đúng, khóa để không có hai lượt cùng lúc. Nhưng nó **không trả lời được câu hỏi duy nhất người dùng mang tới: "biến thể nào trả lời tốt hơn?"**

- Nó so chi phí, tốc độ, độ dài và tỉ lệ "không lỗi" — **không có điểm chất lượng nào**, và **giao diện không hiện câu trả lời** của từng biến thể nên người dùng cũng không tự đọc được.
- Nó lặp lại đúng các lỗi Eval Harness vừa sửa ở E0–E1: tool có tác dụng phụ chạy thật, một task chạy tuần tự tới 40 phút, không có gì dọn lượt bị kẹt.
- Nó trùng việc với Evals (chạy nhiều câu, chấm, so với lần trước) và Auto-Optimize (so prompt, có chấm).

**Đề xuất:** không nâng cấp A/B test thành một hệ thống thứ ba. Chuyển nó thành **"So sánh biến thể" (Compare variants) trong Evals**: cùng một bộ test chạy cho bản hiện tại và 1–3 biến thể (prompt / model), trên đúng bộ máy Evals đã có — chạy song song, tool chạy giả, chấm chống bị lừa, tính credit, sweeper. Kết quả là bảng **chất lượng + chi phí + tốc độ** và nút **"Áp dụng biến thể này"**. Sau đó gỡ tab A/B test.

Mục 6 có phương án giữ A/B test riêng và nâng cấp, kèm lý do tôi không chọn.

## 2. A/B test hiện tại

### 2.1 Luồng

```
Tab A/B Tests ─► tạo (2–5 biến thể: tên + prompt? + model?; 1–20 câu hỏi; file đính kèm theo câu)
             ─► ab_tests (draft) + ab_test_variants + ab_test_runs (một dòng mỗi câu × biến thể)
             ─► Start → Celery run_ab_test (hàng đợi agent_runs, tối đa 45 phút)
                    for mỗi (câu, biến thể), tuần tự:
                       mỗi 5 run: xem đã huỷ chưa; quá 35 phút: dừng
                       chép agent (đã tách khỏi phiên DB), áp prompt / model của biến thể
                       tạo Run → giữ credit → AgentEngine.run (tool THẬT) → xác nhận credit
                       3 lỗi liên tiếp → failed
                    tổng hợp theo biến thể: success_rate, avg_cost / tokens / duration / output_length
UI: thẻ biến thể (huy hiệu "rẻ nhất", "nhanh nhất", "ít lỗi nhất") + ma trận câu × biến thể (trạng thái, thời gian, chi phí)
```

### 2.2 Làm tốt — giữ lại ý tưởng

- Biến thể không ghi đè agent thật: agent được tách khỏi phiên DB trước khi áp prompt (REL-6). [code]
- Credit giữ trước, xác nhận sau, hoàn khi lỗi; dừng sau 3 lỗi liên tiếp. [code]
- Một lượt đang chạy mỗi agent (advisory lock); giới hạn tạo 5 / giờ, bắt đầu và huỷ cũng có giới hạn. [code]
- Kiểm tra quyền: chỉ chủ lượt A/B test; WebSocket kiểm người dùng và quyền sở hữu. [code]
- File đính kèm: kiểm loại, số lượng, đường dẫn; chỉ sửa được khi còn draft. [code]
- Chạy lại sau lỗi tạm thời bỏ qua các run đã xong (không trả tiền hai lần). [code]

### 2.3 Dữ liệu dev

3 lượt A/B test trên 1 agent (1 completed, 1 failed, 1 cancelled), cộng lượt thử của tôi hôm nay. Gần như chưa được dùng — đổi được mà không cần giữ tương thích.

## 3. Vấn đề

Ký hiệu mức: 🔴 rủi ro thật · 🟠 kết quả sai / gây hiểu lầm · 🟡 thiếu.

### 3.1 Không trả lời được "biến thể nào tốt hơn"

| # | Mức | Vấn đề | Bằng chứng |
|---|---|---|---|
| Q1 | 🟠 | **Không chấm chất lượng.** "Tốt nhất" chỉ theo rẻ nhất, nhanh nhất, ít lỗi nhất. Biến thể trả lời sai mà rẻ vẫn thắng. | [code] `ResultsView.vue` `bestByMetric` |
| Q2 | 🟠 | **Không xem được câu trả lời.** Ma trận chỉ có trạng thái, thời gian, chi phí; không có câu trả lời, không có link tới run. | [code] |
| Q3 | 🟠 | **Chi phí trung bình chỉ tính trên run thành công** — biến thể hay lỗi trông rẻ hơn thực tế. | [code] `avg_cost` từ `success_runs` |
| Q4 | 🟠 | Mỗi câu chạy một lần, tối đa 20 câu: chênh lệch nhỏ về chi phí / tốc độ chủ yếu là nhiễu, nhưng giao diện gắn huy hiệu "tốt nhất" như thể chắc chắn. | [code] |
| Q5 | 🟠 | **Biến thể "giữ nguyên" không cố định:** biến thể không có prompt dùng prompt của agent *lúc chạy*, không phải lúc tạo. Sửa agent giữa chừng là so với một thứ khác. | [code] |
| Q6 | 🟠 | Agent dùng Prompt Library: engine luôn lấy prompt từ template → **prompt của biến thể bị bỏ qua mà không báo**. | [code] (cùng lỗi Playground đã gỡ) |

### 3.2 An toàn và đúng đắn

| # | Mức | Vấn đề | Bằng chứng |
|---|---|---|---|
| S1 | 🔴 | **Tool có tác dụng phụ chạy thật**: 5 biến thể × 20 câu với agent có `email_send` = tới 100 email thật mỗi lần bấm. | [code] `engine.run` không có `dry_run_tools` |
| S2 | 🟠 | **Model không tồn tại vẫn được nhận**; lúc chạy âm thầm đổi sang `claude-haiku-4-5` (hằng số trong code). Lượt thử: biến thể "gpt-does-not-exist" chạy Claude Haiku và lỗi "Anthropic account has no credits" — lượt A/B vẫn **completed**. | [thử] |
| S3 | 🟠 | Model của biến thể không được kiểm theo gói lúc tạo (chỉ khi chạy, qua `select_model`). | [code] |
| S4 | 🟠 | **Run của A/B test lẫn vào danh sách Runs** (không có `origin`), và có thể được chọn làm Example. | [thử] 2/2 run hiện trong Runs |
| S5 | 🟠 | Agent bật "hỏi trước khi dùng tool": run đứng chờ người duyệt giữa lượt A/B test (không ai trông). | [code] |
| S6 | 🟡 | Lượt bị cắt ở 35 phút vẫn báo **completed**. | [code] |

### 3.3 Độ bền và tải

| # | Mức | Vấn đề | Bằng chứng |
|---|---|---|---|
| R1 | 🔴 | **Một task Celery chạy tuần tự tới 45 phút** trên hàng đợi `agent_runs`, giữ một slot worker suốt thời gian đó. | [code] |
| R2 | 🔴 | **Không có sweeper:** worker chết → lượt nằm ở `running` mãi, agent bị khóa ("already has an active A/B test") cho tới khi broker giao lại task (mặc định 1 giờ) hoặc mãi mãi. | [code] |
| R3 | 🟠 | Run đang chạy dở khi worker chết: id ngẫu nhiên → lần sau tạo run mới; credit tạm giữ chỉ được hoàn khi reaper chạy (~65 phút). | [code] |
| R4 | 🟡 | Huỷ chỉ được xem mỗi 5 run. | [code] |

### 3.4 Trùng lặp sản phẩm

| | A/B test | Evals | Auto-Optimize |
|---|---|---|---|
| Bộ câu hỏi | gõ lại mỗi lần | bộ test lưu lại, sửa được, nhập / xuất, thêm từ run | lấy từ bộ test + run bị 👎 |
| So prompt / model | ✅ | ❌ (chỉ so phiên bản agent) | ✅ (prompt; model thì không) |
| Chấm chất lượng | ❌ | ✅ | ✅ |
| Chạy an toàn, song song, tự sửa | ❌ | ✅ | một phần |
| Áp dụng kết quả | ❌ | — | ✅ |

Phần duy nhất A/B test có mà Evals chưa có là **"chạy cùng bộ câu hỏi với một prompt / model khác chưa lưu"**. Đó là phần cần giữ.

## 4. Thiết kế đề xuất — "So sánh biến thể" trong Evals

### 4.1 Người dùng thấy gì

Trong tab Evals, ở bộ test đang chọn, cạnh **Run eval** có **Compare variants**:

1. Thêm 1–3 biến thể. Mỗi biến thể: tên, system prompt (mặc định là prompt hiện tại để sửa), model (chọn từ danh mục, đã lọc theo gói). Có "Bắt đầu từ phiên bản…" để lấy prompt / model của một phiên bản cũ trong Version History.
2. Ước tính credit: (1 + số biến thể) × giá bộ test, kèm phần chấm.
3. Chạy: bản hiện tại và từng biến thể là các lượt eval cùng một **nhóm so sánh**, chạy song song trong giới hạn.
4. Kết quả:

```
                    Đạt     Chập chờn   Trượt so với hiện tại   Chi phí / câu   Thời gian / câu
Hiện tại (v7)       8/10    0           —                       1,2 cr          3,1 s
B · prompt ngắn     10/10   0           0                       1,0 cr          2,4 s     [Áp dụng]
C · model khác      9/10    1           1  (câu 4)              2,8 cr          4,0 s     [Áp dụng]
```

   Mỗi câu: câu trả lời của từng biến thể cạnh nhau, so từng dòng với bản hiện tại (dùng lại `lineDiff`).
5. **Áp dụng**: lưu prompt / model của biến thể vào agent qua đúng API cập nhật agent → tạo một phiên bản (Version History), có thể khôi phục; nếu bộ test đang bật "tự chạy sau khi lưu" thì nó chạy luôn để xác nhận.

### 4.2 Bên dưới

- `eval_runs` thêm `compare_group` (id chung của một lần so sánh) và `variant` (JSONB: `{name, system_prompt?, model?}`; NULL = bản hiện tại).
- **Ghi đè theo run, không đụng agent:** run của câu test mang `overrides` (cột JSONB mới trên `runs`, chỉ được đặt bởi `eval_runner` cho run `origin = eval`). `_execute_inner` áp chúng lên **bản sao tách khỏi phiên DB** của agent trước khi gọi engine. Một test quét mã nguồn bảo đảm chỉ một chỗ đặt `overrides` (như `memory_subject`).
- Prompt của biến thể được dùng **cả khi agent dùng Prompt Library**: biến thể có prompt thì bỏ qua template cho run đó, và giao diện nói rõ (Q6).
- Model của biến thể được kiểm **lúc tạo**: phải có trong danh mục, đang bật, gói dùng được, hỗ trợ tool nếu agent có tool. Không còn đổi ngầm sang model khác (S2, S3).
- So chất lượng = chính các điều kiện của bộ test + bộ chấm E2 (ranh giới ngẫu nhiên, structured output, cache, tính credit).
- Chi phí / thời gian trung bình tính trên **mọi** run của biến thể, kèm số run lỗi riêng (Q3).
- Không gắn "tốt nhất" khi chênh lệch nhỏ hơn mức nhiễu: chất lượng xếp theo số câu đạt; chi phí / thời gian chỉ ghi "rẻ hơn / nhanh hơn" khi chênh ≥ 15% (Q4).
- Kế thừa toàn bộ E0–E5: tool chạy giả (S1, S5), hàng đợi + chạy song song + sweeper (R1–R4), run có `origin = eval` nên không lẫn vào Runs (S4), trạng thái `partial` (S6).

### 4.3 Bảo mật và rào chắn

| Rủi ro | Rào chắn |
|---|---|
| Biến thể ghi đè agent thật | Ghi đè chỉ trên bản sao tách khỏi phiên DB; test chạy lượt so sánh rồi kiểm agent (prompt, model, version) không đổi. "Áp dụng" là đường duy nhất ghi vào agent, qua API cập nhật thông thường (quyền, phiên bản, audit). |
| Ghi đè lọt sang run khác | `overrides` chỉ đặt bởi `eval_runner` và chỉ được đọc khi `origin = eval`; test quét mã nguồn; run con của bước / giao việc **không** thừa hưởng ghi đè. |
| Prompt biến thể quá lớn / chèn lệnh | Giới hạn 50.000 ký tự như prompt agent; guardrails của agent vẫn áp dụng cho run. |
| Dùng model đắt ngoài gói | Kiểm lúc tạo theo danh mục và gói; credit tính theo đúng model; ước tính phải vừa số dư (×(1 + số biến thể)). |
| Chiếm worker / quota | Đếm vào giới hạn eval cùng lúc (mỗi lần so sánh = 1 + N lượt); giới hạn bắt đầu 20 / giờ; giới hạn tốc độ judge sẵn có. |
| Đọc kết quả của người khác | Như Evals: lọc theo chủ bộ test; scope `evals:read` / `evals:run`. |

### 4.4 Ảnh hưởng tới tính năng khác

| Tính năng | Thay đổi |
|---|---|
| A/B test | Gỡ: tab, API `/ab-tests`, task `run_ab_test`, WebSocket, trang admin A/B tests, 3 bảng (migration có sao lưu trước), file đính kèm của các lượt cũ. |
| Evals | Thêm nhóm so sánh và biến thể; lượt eval thường không đổi. |
| Engine / worker | `_execute_inner` đọc `run.overrides` cho run `origin = eval`. Không đổi gì với run khác. |
| Auto-Optimize | Không đổi. Về sau có thể cho "So sánh biến thể" nhận ứng viên Auto-Optimize đề xuất. |
| Version History | "Áp dụng" tạo phiên bản như mọi lần sửa; nếu bộ test bật tự chạy thì chạy luôn. |
| Admin | Trang A/B tests của admin bị gỡ; (tuỳ chọn) admin xem lượt eval thay thế. |

## 5. Các phase

Mỗi phase: test tự động → rà soát bảo mật / tối ưu → chạy thật trên tài khoản chính (mọi lần chờ có giới hạn) → commit.

| Phase | Việc | Ước lượng | Cổng |
|---|---|---|---|
| **V1 — Ghi đè theo run** | `runs.overrides`, áp trên bản sao trong `_execute_inner` cho run eval; kiểm model lúc tạo; prompt biến thể thắng Prompt Library; test quét mã. | 0,5 ngày | Một lượt eval có ghi đè: agent thật không đổi (prompt, model, version); run dùng đúng model / prompt; run khác không bị ảnh hưởng. |
| **V2 — Nhóm so sánh** | `compare_group`, `variant` trên `eval_runs`; API bắt đầu so sánh (kiểm tất cả trước, tạo 1 + N lượt trong một giao dịch); ước tính; huỷ cả nhóm; kết quả nhóm (đạt / chập chờn / trượt so với hiện tại / chi phí / thời gian, tính trên mọi run). | 1 ngày | 3 biến thể × 10 câu chạy song song; chi phí đúng; huỷ dừng cả nhóm. |
| **V3 — Giao diện** | Hộp "Compare variants" (biến thể từ prompt hiện tại / phiên bản cũ, model theo gói), bảng kết quả, câu trả lời cạnh nhau, **Áp dụng** (xác nhận, tạo phiên bản). | 1 ngày | Trên trình duyệt: so 2 biến thể, áp dụng biến thể thắng, thấy phiên bản mới trong Version History. |
| **V4 — Gỡ A/B test** ✅ | Sao lưu DB; gỡ tab, API, task, WebSocket, admin, bảng, file đính kèm cũ; tài liệu (`features/evals.md`, mục lục), bộ test case. | 0,5 ngày | Tìm khắp repo không còn tham chiếu; toàn bộ test đạt; trang agent không còn tab A/B. |

Tổng: **khoảng 3 ngày.** Dự kiến làm V1–V3 trước V4; bạn chọn gỡ trước, nên từ giờ tới khi có V1–V3 nền tảng không có cách so prompt / model trên cùng bộ câu hỏi (Auto-Optimize vẫn so prompt).

V4 đã làm: migration `wk1d2r3o4p5a` xoá 3 bảng (run do A/B test tạo vẫn giữ — đó là run thường, có giao dịch credit riêng); thư mục đính kèm `ab_*` cũ được `cleanup_orphan_uploads` dọn; route, task, WebSocket, trang admin, tab, mục bảng giá và tài liệu đã gỡ. Sao lưu dữ liệu A/B trên dev nằm ngoài repo. Kèm hai lỗi tìm ra khi kiểm tra: `RunOut` thiếu `parent_run_id` (nút "Add to test suite" hiện cả trên run của bước) và thẻ ứng viên Auto-Optimize còn dùng kiểu `lineDiff` cũ.

## 6. Phương án khác: giữ A/B test riêng và nâng cấp

Phải làm: tool chạy giả, chấm chất lượng, hiện câu trả lời, kiểm model, origin riêng, chuyển sang hàng đợi + chạy song song + sweeper, trạng thái partial, áp dụng biến thể. Tức là **dựng lại gần hết những gì Evals vừa có** (ước tính ~4–5 ngày), rồi duy trì hai hệ thống giống nhau, và người dùng vẫn phải chọn giữa ba tab làm việc gần giống nhau. Tôi không khuyên.

Lợi thế duy nhất của A/B test riêng: thử nhanh vài câu không cần bộ test. Phương án đề xuất bù bằng ô **"Thử nhanh"** trong hộp so sánh: dán vài câu hỏi (kèm một tiêu chí chấm chung) → tạo bộ test tạm, có thể giữ lại.

## 7. Kiểm thử

- **Ranh giới ghi đè:** agent thật không đổi sau lượt so sánh (prompt, model, `version`, `updated_at`); run thường cùng lúc không bị ghi đè; run con của bước / giao việc không thừa hưởng; quét mã: chỉ `eval_runner` đặt `overrides`.
- **Model:** không tồn tại / tắt / ngoài gói / không hỗ trợ tool → bị từ chối lúc tạo (422), không bao giờ đổi ngầm.
- **Prompt Library:** biến thể có prompt → run dùng prompt biến thể; không có → dùng template.
- **Tác dụng phụ:** tool giả đếm số lần gọi = 0 với `email_send`, `http_request`.
- **Tiền:** ước tính ×(1 + N); kiểm số dư; tổng credit đúng; không trả hai lần khi worker chết.
- **Giới hạn:** đếm vào giới hạn eval cùng lúc; rate limit; người khác 404; API key cần scope.
- **Áp dụng:** tạo đúng một phiên bản; khôi phục được; tự chạy bộ test nếu bật.
- **Gỡ A/B:** migration trên bản copy DB dev trước; không còn route / task / bảng; file đính kèm cũ bị xoá.
- **Trình duyệt, tài khoản chính:** so 2 biến thể, đọc câu trả lời cạnh nhau, áp dụng, kiểm Version History; màn hình điện thoại.

## 8. Cần bạn quyết định

1. **Hướng đi:** gộp vào Evals thành "So sánh biến thể" và gỡ A/B test *(đề xuất)*, hay giữ A/B test riêng và nâng cấp (mục 6)?
2. **Thử nhanh không cần bộ test** (dán vài câu → bộ test tạm): có làm không? *(đề xuất: có, nhỏ)*
3. **File đính kèm theo câu hỏi** (A/B test có, Evals chưa): bỏ *(đề xuất — chưa ai dùng)* hay thêm vào Evals (~0,5 ngày)?
4. **Trang admin A/B tests:** gỡ *(đề xuất)* hay thay bằng trang admin xem lượt eval?
