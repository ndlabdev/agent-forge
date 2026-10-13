# Agent with Steps — Plan làm cho các bước dễ dùng

> Created: 2026-10-13 · Trạng thái: **ĐÃ LÀM XONG S1–S6** (2026-10-13). Quyết định đã chốt ở mục 7; kết quả kiểm thử: [`features/multi-step-steps-test-cases.md`](features/multi-step-steps-test-cases.md); định dạng hiện tại: [`features/multi-step-agents.md`](features/multi-step-agents.md) §2.
> Nền: phân tích 4 loại bước ngày 2026-10-13 (đọc code + 5 phép thử trên Postgres thật).
> Mục tiêu do bạn đặt: **dễ sử dụng, dễ setup, dễ hiểu — không phức tạp hóa.**

## 1. Thước đo cho mọi quyết định trong plan này

Một người chưa đọc tài liệu phải làm được ba việc sau mà không gặp bất ngờ:

1. Dựng "viết nháp → tôi duyệt → đăng" trong dưới 2 phút, không gõ một dấu ngoặc nhọn nào.
2. Thêm, kéo, xóa một bước mà các bước khác **không âm thầm đổi nghĩa**.
3. Đọc lại một agent do người khác dựng và hiểu nó làm gì, từ trên xuống dưới, không phải lần theo số bước.

Cái gì không phục vụ ba việc này thì không thêm. Vì vậy plan này **bỏ bớt** nhiều hơn là thêm.

## 2. Vấn đề hiện tại, gọn lại

| # | Vấn đề | Vì sao khó dùng |
|---|---|---|
| 1 | Bước được trỏ tới bằng số thứ tự; kéo / xóa bước không sửa tham chiếu | Chèn một bước là điều kiện, đường quay lại và `{{step_N.result}}` trỏ sai mà không báo |
| 2 | Bước Condition là "nhảy tới bước N" | Nhánh "then" chạy xong chạy luôn nhánh "else" (đã thử: cả 6 agent đều chạy). Người dùng nghĩ là if/else |
| 3 | Điều kiện so trên văn bản tự do | "not approved" *contains* "approved" → đúng; "YES." *equals* "yes" → sai |
| 4 | Phải tự gõ `{{step_2.result}}` | Phải nhớ cú pháp và nhớ số bước |
| 5 | Từ chối không kèm lý do | Bước làm lại chỉ biết "rejected", viết lại y như cũ |
| 6 | "Skip" đưa chuỗi rỗng cho bước sau; nhánh song song lỗi đưa dòng lỗi vào prompt | Bước sau tốn tiền xử lý rác, run vẫn báo thành công |
| 7 | Run chờ duyệt chiếm chỗ chạy đồng thời | Agent có bước duyệt chạy theo lịch có thể khóa mọi run khác của tài khoản |

Dữ liệu hiện có (DB dev): 16 agent nhiều bước — 36 bước agent, 4 bước parallel, 3 bước approval, **0 bước condition**; 27 mẫu có `{{step_N.result}}`; không có run nhiều bước nào đang chạy hay đang chờ. Tức là: đổi được mà không phải giữ tương thích cho bước Condition.

## 3. Thiết kế mới

### 3.1 Ý chính: ba loại bước, và "chỉ chạy khi…" là một lựa chọn trên bước

Hiện nay có bốn loại bước, trong đó Condition là loại khó hiểu nhất. Đề xuất:

| Trước | Sau |
|---|---|
| Agent Step | **Run an agent** |
| Parallel | **Run agents at the same time** |
| Approval | **Ask me to approve** |
| Condition (nhảy tới bước N) | **Bỏ.** Thay bằng một lựa chọn trên *bất kỳ* bước nào: **"Only run this step when…"** |

Các bước luôn chạy **từ trên xuống dưới**. Không còn "nhảy". Một bước có điều kiện mà điều kiện không đúng thì bị bỏ qua, và run đi tiếp xuống bước dưới.

Cùng một bài toán, trước và sau:

```
TRƯỚC (đang sai: cả hai nhánh đều chạy)          SAU
1. Classifier                                    1. Classifier
2. Condition: step 1 contains "billing"          2. Billing agent     — only when step 1 · category is "billing"
     then → Step 3, else → Step 4                3. Tech agent        — only when step 1 · category is "technical"
3. Billing agent                                 4. Wrap-up
4. Tech agent
5. Wrap-up
```

Đọc bản "sau" từ trên xuống là hiểu. Không có gì để lần theo.

**Vòng lặp tổng quát bị bỏ.** Chỗ duy nhất còn quay lại là "bị từ chối → làm lại" của bước duyệt (3.4), vì đó là chỗ người dùng thật sự cần. Việc này cũng xóa luôn nguy cơ vòng lặp đốt tiền.

### 3.2 Tham chiếu theo bước, không theo số

Mỗi bước có một **mã cố định** (ẩn, 8 ký tự) và một **tên tùy chọn** ("Draft", "Review"). Mọi tham chiếu lưu theo mã:

| Người dùng thấy | Lưu trong DB |
|---|---|
| `{{step_2.result}}` (số hiện theo vị trí hiện tại) | `{{step:a1b2c3d4.result}}` |
| "If rejected → redo from Step 1 · Draft" | `on_reject: "a1b2c3d4"` |
| "only when Step 1 · category is billing" | `when: {source: "step:a1b2c3d4.output.category", …}` |

- **Kéo một bước:** mọi nơi nhắc tới nó tự đổi số hiển thị. Không tham chiếu nào đổi nghĩa.
- **Xóa một bước đang được nhắc tới:** trình soạn hỏi trước ("Step 3 và Step 5 dùng kết quả của bước này"), và sau khi xóa thì đánh dấu đỏ các chỗ đó — không lưu được cho tới khi sửa.
- **Trỏ tới bước phía sau** (chưa chạy): bị từ chối khi lưu, trừ "làm lại từ bước…" của bước duyệt.
- Số bước do server đánh theo thứ tự; client không gửi số nữa.

Trong lúc chạy không đổi gì lớn: mỗi run vẫn mang bản sao các bước của nó, nên runner chỉ cần dịch mã → vị trí một lần khi bắt đầu. State của LangGraph giữ nguyên dạng — run đang chờ duyệt lúc deploy không bị ảnh hưởng.

### 3.3 Không phải gõ ngoặc nhọn

Trên mỗi ô task có một hàng nút "Insert":

```
Insert:  [ The task ]  [ Previous step ]  [ Step 1 · Draft ▾ ]  [ Step 2 · Review ▾ ]
```

- **The task** → `{{input}}` — cái người dùng gõ khi chạy agent.
- **Previous step** → `{{previous}}` — kết quả của bước ngay trên. Dựng chuỗi tuần tự không cần biết số bước nào; chèn một bước vào giữa thì `{{previous}}` tự là bước mới.
- **Step N ▾** → kết quả của bước đó; nếu agent của bước có *output schema* thì menu liệt kê từng trường (`category`, `confidence`…); với bước chạy song song thì liệt kê từng agent.

Vẫn gõ tay được như cũ. Bước mới thêm (không phải bước đầu) có sẵn `{{previous}}` trong ô task, nên trường hợp phổ biến nhất không cần làm gì.

### 3.4 Từng loại bước

#### Run an agent

| Cài đặt | Thay đổi |
|---|---|
| Agent | Như cũ. **Mới:** agent đang bật duyệt tool không chọn được làm bước (lý do hiện ngay trong danh sách) — run của bước không có ai để hỏi. |
| Task | Hàng nút Insert (3.3). |
| Mode | Như cũ (Agent run / Deep research). **Sửa:** ước tính credit tính cả hệ số Deep Research. |
| If this step fails | "Stop the run" (mặc định) / "Continue without it". Đổi tên từ stop / skip. |
| Only run this step when… | Mới (3.5). |

Khi chọn "Continue without it": trình soạn chỉ ra bước nào phía dưới đang dùng kết quả của bước này, và gợi ý bật "only when Step N has a result" cho chúng. Không tự bật — chỉ gợi ý.

#### Run agents at the same time

| Cài đặt | Thay đổi |
|---|---|
| 2–5 agent, mỗi agent một task | Như cũ. |
| Kết quả | Vẫn dùng được cả khối (`{{step_2.result}}`), nhưng **ghi tên agent** thay cho "[Branch 1]", và **lấy riêng được từng agent** qua nút Insert. |
| If one of them fails | "Stop the run" / "Continue with the others". Khi tiếp tục: kết quả ghép **không chứa dòng lỗi** — chỉ gồm các agent đã xong. Trang run vẫn ghi rõ agent nào lỗi. |

#### Ask me to approve

| Cài đặt | Thay đổi |
|---|---|
| Nội dung cần duyệt | **Mặc định hiện kết quả của bước ngay trên** — không phải viết gì. Ô "Question" là tùy chọn. |
| Khi từ chối | Người duyệt có ô **"What should change?"** (tùy chọn). |
| If rejected | "Stop the run" / "Redo from: [bước]". Khi làm lại, ghi chú của người duyệt **tự được thêm vào task của bước làm lại** ("Reviewer's note: …"). Không cần cú pháp nào. Tối đa 5 vòng, ghi rõ trên giao diện. |
| If nobody answers in | 10 phút … 24 giờ → run dừng (như cũ). **Mới:** một thông báo nhắc khi còn nửa thời gian. |
| Vị trí | **Mới:** không được là bước đầu tiên (chưa có gì để duyệt). |

#### Only run this step when… (trên mọi bước)

```
☑ Only run this step when   [ Step 1 · Classifier ▾ ] [ category ▾ ]   [ is ▾ ]   [ billing        ]
```

- **Nguồn:** kết quả của một bước phía trên, hoặc một trường của nó nếu agent có output schema.
- **Phép so:** *is · is not · contains · doesn't contain · has a result · has no result*. Bỏ regex khỏi giao diện.
- **So khoan dung hơn:** *is* bỏ qua hoa thường, khoảng trắng và dấu câu ở cuối ("YES." *is* "yes" → đúng). *contains* so theo **nguyên từ** ("disapproved" không *contains* "approved").
- **Bước bị bỏ qua** hiện là "Skipped — condition not met" trên trang run và trong chat, kết quả của nó là rỗng.
- Khi nguồn là văn bản tự do, trình soạn có một dòng gợi ý: *"Để rẽ nhánh chắc chắn, cho agent quyết định một định dạng trả lời cố định (Structured output), rồi chọn trường ở đây."* "not approved" vẫn *contains* "approved" — giới hạn của so chữ; cách đúng là so trên trường.

### 3.5 Trình soạn bước

```
┌ Steps ────────────────────────────────────────────────────────────────┐
│ 1  Run an agent · Writer                                  ⋮⋮  ⌃ ⌄  🗑 │
│    Runs Writer with the task you give the agent.                      │
│                                                                       │
│ 2  Ask me to approve                                      ⋮⋮  ⌃ ⌄  🗑 │
│    Shows you the result of step 1. If rejected: redo from step 1,     │
│    with your note (up to 5 rounds).                                   │
│                                                                       │
│ 3  Run an agent · Publisher                               ⋮⋮  ⌃ ⌄  🗑 │
│    Runs Publisher with the result of step 1.                          │
│                                                                       │
│ [ + Add a step ▾ ]   Run an agent · Run agents at the same time ·     │
│                      Ask me to approve                                │
└───────────────────────────────────────────────────────────────────────┘
   ≈ 2 credits per run
```

- **Mỗi bước có một câu mô tả do hệ thống viết** từ cài đặt của nó. Đọc các câu đó là hiểu agent làm gì — đây là việc số 3 ở mục 1.
- **Thu gọn mặc định**; bấm vào bước mới mở ra các ô cài đặt.
- **Bắt đầu từ mẫu** khi tạo agent nhiều bước: "Draft → approve → publish", "Classify → route", "Several reviewers → one summary", hoặc trống. Mẫu chỉ điền sẵn cấu trúc; người dùng chọn agent của mình.
- **Lỗi nói bằng lời**, tại đúng bước: "Step 3 dùng kết quả của một bước đã bị xóa", "Step 2 cần một agent".
- **Ước tính credit mỗi lần chạy** ngay dưới danh sách (đã có phép tính dùng chung; đề xuất từ trước, chưa làm).

## 4. Thay đổi kỹ thuật

### 4.1 Định dạng một bước

```jsonc
{
  "id": "a1b2c3d4",                 // mới — cố định suốt đời bước
  "name": "Draft",                  // mới — tùy chọn
  "step_type": "agent",             // agent | parallel | approval   (condition: bỏ)
  "agent_id": "…",
  "task_template": "Write about {{input}}",
  "on_error": "stop",               // stop | continue   (skip đổi tên)
  "research": null,
  "when": {                         // mới — tùy chọn, trên mọi loại bước
    "source": "step:9f8e7d6c.output.category",
    "operator": "is",               // is | is_not | contains | not_contains | has_result | no_result
    "value": "billing"
  }
}
```

Tham chiếu trong mẫu: `{{input}}`, `{{previous}}`, `{{step:<id>.result}}`, `{{step:<id>.<n>.result}}` (agent thứ n của bước song song), `{{step:<id>.output.<trường>}}`. Bước duyệt: `on_reject: "<id>"` thay cho `on_reject_step: <số>`.

### 4.2 Backend

| Chỗ | Việc |
|---|---|
| `schemas/pipeline.py` | `id`, `name`, `when`; bỏ `condition`; kiểm tra: mã không trùng, tham chiếu chỉ trỏ lên trên (trừ `on_reject`), bước duyệt không đứng đầu, `when` hợp lệ. Server đánh `step_number`. |
| `core/pipeline_refs.py` (mới, hàm thuần) | Đọc và thay tham chiếu; chuyển qua lại giữa dạng lưu (mã) và dạng hiển thị (số); liệt kê bước nào dùng bước nào. Dùng chung cho API, runner và việc kiểm tra khi lưu. |
| `core/pipeline_graph.py` | Mỗi node kiểm tra `when` trước khi chạy → bỏ qua thì ghi kết quả rỗng và phát sự kiện `step_skipped`. Bỏ handler `_condition` và các cạnh nhảy; giữ cạnh quay lại của bước duyệt. Kết quả song song: ghép theo tên agent, lưu thêm kết quả từng agent; khi "continue" thì không ghép dòng lỗi. Bước duyệt: nhận thêm ghi chú, thêm vào task của bước làm lại. |
| So điều kiện | Viết lại `_evaluate_condition`: 6 phép so, *is* khoan dung, *contains* theo nguyên từ; đọc trường từ `Run.output` của run con. Bỏ regex. |
| `workers/pipeline_runner.py` | Dịch mã → vị trí khi run bắt đầu; lưu `output` của run con vào state để điều kiện đọc được trường. |
| `api/v1/agents.py` | Từ chối bước trỏ tới agent đang bật duyệt tool (`STEP_AGENT_NEEDS_APPROVAL`). Trả về các bước ở dạng lưu; frontend đổi sang dạng hiển thị. |
| `api/v1/approvals.py` + model | Thêm `comment` (tới 1.000 ký tự) khi từ chối. |
| `core/run_cost.py` | Tính hệ số Deep Research của bước. |
| Nhắc duyệt | Trong task `process_paused_runs` sẵn có: gửi một thông báo khi yêu cầu duyệt còn nửa thời gian (đánh dấu để chỉ gửi một lần). |
| Migration | (1) Thêm `id` cho mọi bước đang lưu trong `agents.pipeline`; đổi `{{step_N.result}}` → `{{step:<id>.result}}` (27 mẫu), `on_reject_step` → `on_reject` (3 bước), `skip` → `continue` (6 bước). (2) `approval_requests.comment`. (3) Dừng lại nếu gặp bước `condition` (hiện có 0) hoặc run nhiều bước đang mở (hiện có 0). Bản sao các bước trong `runs.pipeline` của run cũ **giữ nguyên** — trang run đọc được cả hai dạng. |

### 4.3 Frontend

| Chỗ | Việc |
|---|---|
| `agent/StepsForm.vue` | Tách thành: danh sách bước (thu gọn + câu mô tả), form cho từng loại bước, hàng nút Insert, khối "Only run this step when…". Hiện tại là một file 700 dòng. |
| `utils/pipelineRefs.ts` (mới) | Bản client của `pipeline_refs.py`: mã ↔ số hiển thị, tìm bước đang dùng bước khác. |
| Mẫu khởi đầu | 3 mẫu + "trống" ở màn tạo agent nhiều bước. |
| `run/PipelineSteps.vue`, chat | Trạng thái "Skipped — condition not met"; tên bước; kết quả từng agent của bước song song. |
| Thẻ duyệt (`approval/Card.vue`, trang duyệt, chat) | Ô "What should change?" khi bấm Reject. |
| Diff phiên bản | Câu mô tả bước thay cho JSON thô. |

## 5. Các phase

Mỗi phase: test tự động → rà soát an toàn / bảo mật / tối ưu → chạy trên trình duyệt bằng tài khoản chính → commit. Mỗi phase để lại sản phẩm dùng được.

| Phase | Việc | Ước lượng | Xong khi |
|---|---|---|---|
| **S1 — Bước có mã, tham chiếu không vỡ** | Định dạng mới (`id`, `name`), `pipeline_refs`, migration, runner dịch mã; trình soạn: kéo / xóa an toàn, cảnh báo khi xóa bước đang được dùng, hàng nút Insert, `{{previous}}`. | 3 ngày | Kéo bước 1 xuống dưới bước 3: mọi tham chiếu vẫn đúng nghĩa (test + trình duyệt). 16 agent hiện có chạy ra kết quả như trước migration. |
| **S2 — "Only run this step when…" thay Condition** | `when` trên mọi bước, 6 phép so, đọc trường có cấu trúc, trạng thái Skipped; gỡ loại bước Condition và các đường nhảy. | 2,5 ngày | Bài toán "classify → route" ở 3.1 chạy đúng một nhánh (test + chạy thật). "YES." *is* "yes" → đúng; "disapproved" không *contains* "approved". |
| **S3 — Duyệt** | Ghi chú khi từ chối, tự thêm vào bước làm lại; mặc định hiện kết quả bước trên; không đứng đầu; nhắc khi còn nửa thời gian. | 1,5 ngày | Từ chối kèm "ngắn hơn" → bước làm lại nhận được ghi chú đó (chạy thật, xem task của run con). |
| **S4 — Song song và bước agent** | Tên agent trong kết quả ghép, lấy riêng từng agent, "continue with the others" không đưa lỗi vào prompt; chặn agent cần duyệt tool; ước tính có Deep Research; gợi ý khi "continue without it". | 1,5 ngày | Phép thử cũ "nhánh lỗi + skip" cho ra task không chứa chữ "failed". |
| **S5 — Trình soạn dễ đọc** | Câu mô tả từng bước, thu gọn, mẫu khởi đầu, lỗi bằng lời, ước tính credit mỗi lần chạy, diff phiên bản dễ đọc; tài liệu; bộ test case trên tài khoản chính. | 2,5 ngày | Dựng "draft → approve → publish" từ mẫu trong trình duyệt mà không gõ ngoặc nhọn. |
| **S6 — Run chờ duyệt không chiếm chỗ** *(quyết định riêng, mục 7.5)* | Run `waiting_approval` không tính vào giới hạn chạy đồng thời; giới hạn riêng cho số run đang chờ. Phép đếm này nằm ở khoảng 7 chỗ. | 1 ngày | 10 run chờ duyệt không chặn run mới (test + chạy thật). |

Tổng: **khoảng 12 ngày** (S1–S5: 11 ngày). Nếu chỉ làm một phần: **S1 đứng riêng được** và sửa lỗi nặng nhất; S1 + S2 + S3 là phần đổi hẳn trải nghiệm.

## 6. Kiểm thử và an toàn

- **Hàm thuần** (`pipeline_refs`, so điều kiện): đổi qua lại mã ↔ số không mất gì, kể cả khi kéo, xóa, và khi văn bản của người dùng tình cờ chứa `{{step_3.result}}`; bảng chân trị cho 6 phép so.
- **Migration:** chạy trên bản copy của DB dev trước (như đợt chuyển workflow), so từng agent: số bước, và **task mà mỗi bước sẽ nhận** với cùng một đầu vào phải giống hệt trước và sau. Backup trước khi chạy thật.
- **Postgres thật** (kiểu `test_pipeline_exec_pg.py`): bước bị bỏ qua không tạo run con và không tốn credit; `when` đọc trường; vòng làm lại mang ghi chú; song song "continue" không lẫn lỗi; run đang chờ duyệt từ trước migration vẫn tiếp tục được.
- **Bảo mật:**
  - Tham chiếu chỉ trỏ tới bước của chính agent đó — không đọc được kết quả của run hay agent khác qua cú pháp tham chiếu.
  - Ghi chú của người duyệt là văn bản người dùng nhập đi vào prompt: giới hạn 1.000 ký tự, và chèn bằng cùng cơ chế một lượt nên không tự mở ra tham chiếu khác.
  - Giá trị thay vào mẫu vẫn một lượt như hiện nay — kết quả của bước trước không thể tự chèn tham chiếu.
  - Bỏ regex → bỏ luôn bề mặt ReDoS vừa phải vá.
  - Agent cần duyệt tool không làm bước được → không còn run con treo chờ người trong worker.
- **Trình duyệt, tài khoản chính:** ba việc ở mục 1 là ba kịch bản chính; cộng kéo / xóa bước, từng lỗi bằng lời, từng mẫu khởi đầu.

## 7. Các quyết định — đã chốt

Bạn giao "quyết định theo hướng tốt nhất cho client"; đây là điều đã chọn và vì sao.

| # | Câu hỏi | Đã chọn | Vì sao |
|---|---|---|---|
| 1 | Bước Condition | **Bỏ.** Thay bằng "Only run this step when…" trên từng bước. | Người dùng đọc từ trên xuống, không phải lần theo "nhảy tới bước N". Khối if / else lồng nhau làm trình soạn thành cây. |
| 2 | Vòng lặp tổng quát | **Bỏ.** Chỉ còn "bị từ chối → làm lại bước X" (tối đa 5 vòng). | Vòng lặp không người trông là chỗ tốn credit khó thấy nhất. |
| 3 | Phép so regex | **Bỏ.** Sáu phép so bằng lời. | Không ai trong nhóm người dùng mục tiêu viết regex; bỏ luôn bề mặt ReDoS. |
| 4 | Hết hạn duyệt | **Vẫn dừng run**, thêm một lần nhắc ở nửa thời gian. Không có "tự duyệt". | Tự duyệt biến bước duyệt thành hình thức. |
| 5 | Run chờ duyệt | **Không tính** vào giới hạn chạy đồng thời. Giới hạn riêng: **10 run chờ cho mỗi agent** (không phải 20 mỗi tài khoản như đề xuất ban đầu). | Giới hạn theo agent chặn đúng chỗ gây ra (một agent chạy theo lịch mà không ai duyệt) và không phạt các agent khác của tài khoản. |
| 6 | Thành viên tổ chức duyệt thay | **Để sau.** | Cần quy tắc phân quyền riêng. |
| 7 | Tên gọi | "Run an agent", "Run agents at the same time", "Ask me to approve", "Only run this step when…". | Lời thường, nói việc bước làm. |
| 8 | Phạm vi | **S1–S6, tất cả.** | |

Khác với plan ở ba chỗ nhỏ, đều theo hướng ít bất ngờ hơn:

- "If this step fails → Continue without it" lưu là `continue` (trước là `skip`) để không lẫn với "skipped" của điều kiện; API vẫn nhận `skip`.
- Hộp cảnh báo khi xóa bước kể cả bước ngay dưới đang dùng "the result above" (và bước duyệt không có câu hỏi), không chỉ các bước gọi tên nó.
- Số bước gõ tay mà không khớp bước nào (`{{step_9.result}}`) được báo ngay trên bước, không đợi server từ chối.

## 8. Không làm trong đợt này

- Khối if / else lồng nhau, vòng lặp "cho tới khi", lặp qua danh sách.
- Kéo thả dạng sơ đồ (canvas). Danh sách từ trên xuống dễ đọc hơn cho luồng tuyến tính, và là thứ mục 1 đo.
- Đặt model / prompt ngay trong bước (không cần tạo agent riêng) — một thay đổi mô hình lớn, đáng bàn riêng.
- Chạy thử một bước riêng lẻ trong trình soạn.
