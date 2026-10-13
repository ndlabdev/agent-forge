# Agent có các bước — luồng hoạt động (sau đợt làm gọn 2026-10-13)

> Tài liệu này mô tả tính năng **đang chạy như thế nào**: người dùng dựng gì, hệ thống làm gì ở từng bước, và từng tình huống kết thúc ra sao.
> Định dạng dữ liệu và API chi tiết: [`multi-step-agents.md`](multi-step-agents.md) · Vì sao thiết kế như vậy: [`STEPS_SIMPLIFY_PLAN.md`](../STEPS_SIMPLIFY_PLAN.md) · Kết quả test: [`multi-step-steps-test-cases.md`](multi-step-steps-test-cases.md).

## 1. Ý chính trong một phút

- Một **agent có các bước** không tự trả lời. Nó chạy các agent khác, **từ trên xuống dưới**, mỗi bước giao cho một agent một việc.
- Có **ba loại bước**:

| Loại bước | Tên trên giao diện | Làm gì |
|---|---|---|
| `agent` | Run an agent | Chạy một agent với một task. |
| `parallel` | Run agents at the same time | Chạy 2–5 agent cùng lúc, gom kết quả lại. |
| `approval` | Ask me to approve | Dừng lại chờ một người duyệt hoặc từ chối. |

- Bất kỳ bước nào (trừ bước đầu) đều có thể bật **"Only run this step when…"**. Không thỏa điều kiện thì bước đó **bị bỏ qua** và run đi tiếp xuống bước dưới.
- Run **không bao giờ nhảy cóc**. Chỉ có đúng một đường quay lại: người duyệt **từ chối** thì một bước phía trên được làm lại, kèm ghi chú của người duyệt.

Những thứ **đã bỏ** so với trước: bước Condition ("nhảy tới bước N"), phép so regex, vòng lặp tự động không có người.

## 2. Dựng agent

### 2.1 Đường đi trên giao diện

```
New Agent → Agent with steps
   │
   ├─ chọn một mẫu ─────────────┐
   │   • Draft → approve → publish
   │   • Classify → route
   │   • Several at once → one summary
   │                            ├─► các bước được bày sẵn ─► chọn agent cho từng bước ─► Create agent
   └─ Start with one step ──────┘
```

Mỗi bước là một thẻ. Khi đóng, thẻ ghi **một câu nói bước đó làm gì**, ví dụ:

- "Runs LangStack · Writer with the task you give the agent."
- "Pauses and shows you the result above. If you reject, step 1 is redone with your note (up to 5 rounds). Waits up to 1 hour."
- "only when step 1 · category is "billing""

Dưới danh sách bước có dòng **"≈ N credits per run"**, tính lại mỗi khi sửa, kể cả trước khi lưu.

### 2.2 Một bước lấy dữ liệu từ đâu

Trong ô Task (và ô câu hỏi của bước duyệt) có hàng nút **Insert** — không cần gõ ngoặc nhọn:

| Nút | Chèn | Nghĩa |
|---|---|---|
| The task | `{{input}}` | Điều người dùng yêu cầu agent |
| Result above | `{{previous}}` | Kết quả gần nhất phía trên bước này |
| A step above → Result of … | `{{step_2.result}}` | Kết quả của một bước cụ thể |
| A step above → Only &lt;agent&gt; | `{{step_1.2.result}}` | Riêng một agent của bước song song |
| A step above → Field: … | `{{step_1.output.category}}` | Một field trong câu trả lời có cấu trúc |

Bước mới thêm vào tự có sẵn `{{previous}}` (bước đầu tiên: `{{input}}`).

**Điều quan trọng nhất của đợt này:** trên màn hình bạn thấy *số bước* (`step_2`), nhưng hệ thống lưu *mã cố định của bước* (`step:ab12cd34`). Vì vậy:

| Bạn làm | Điều xảy ra |
|---|---|
| Kéo một bước lên / xuống | Các bước khác vẫn trỏ đúng bước cũ; con số hiển thị tự đổi theo. |
| Kéo một bước lên trên bước mà nó dùng | Chữ đỏ: "The task uses step 3, which runs later. Move this step below it." Không lưu được. |
| Xóa một bước đang được bước khác dùng | Hỏi trước: "Step 2 and step 3 use what this step makes…". Xóa xong, chỗ cần sửa được đánh dấu (`{{step_?.result}}`). |
| Xóa một bước không ai dùng | Xóa luôn. |
| Gõ tay số bước không tồn tại | Chữ đỏ: "The task uses step 9, which doesn't exist." |

### 2.3 "Only run this step when…"

Bật công tắc trên bước, rồi chọn ba thứ:

1. **Nhìn vào cái gì** — kết quả của một bước phía trên; hoặc một field có cấu trúc của nó (được đưa lên đầu danh sách vì đáng tin hơn); hoặc quyết định của một bước duyệt.
2. **So thế nào** — `is`, `is not`, `contains`, `doesn't contain`, `has a result`, `has no result`.
3. **So với gì** — ví dụ `billing`.

Cách so:

- `is` / `is not`: không phân biệt hoa thường, bỏ qua dấu nháy bao quanh và dấu chấm câu cuối. "YES." *is* "yes" → đúng.
- `contains`: so theo **nguyên từ**. "disapproved" không *contains* "approved". Nhưng "not approved" vẫn *contains* "approved" — so chữ, không so nghĩa. Giao diện có ghi chú điều này.
- Muốn rẽ nhánh chắc chắn: cho agent phía trên một định dạng trả lời cố định (Structured output) và chọn field của nó.

### 2.4 Điều gì chặn việc lưu

Giao diện ghi lỗi bằng lời ngay trên bước; server kiểm lại y như vậy.

| Tình huống | Kết quả |
|---|---|
| Bước chưa chọn agent, chưa có task | Chữ đỏ trên bước; không lưu |
| Dùng kết quả của bước phía sau, hoặc bước không tồn tại | 422 |
| Bước duyệt đứng đầu (chưa có gì để duyệt) | 422 |
| "Nếu từ chối" trỏ tới bước phía sau hoặc tới một bước duyệt khác | 422 |
| Agent của bước là của người khác, đã xóa, hoặc bản thân nó cũng có các bước | 400 `INVALID_STEP_AGENT` |
| Agent của bước đang bật "hỏi trước khi dùng tool" | Mờ trong danh sách; 400 `STEP_AGENT_NEEDS_APPROVAL` |
| Hơn 20 bước | Không lưu |

Mỗi lần sửa bước tạo một **phiên bản**; tab Versions cho xem diff bằng lời và khôi phục.

## 3. Một run chạy như thế nào

### 3.1 Bản đồ

```
Chat / Run / lịch / webhook / batch / widget / API
        │
        ▼
   tạo Run (mode = pipeline)  ──►  Celery worker
        │
        ▼
   giữ khóa Redis của run  ──►  chụp lại các bước vào run
        │                        (sửa agent sau đó không ảnh hưởng run đang chạy)
        ▼
 ┌──────────────── với từng bước, từ trên xuống ─────────────────┐
 │  có "only when" và không thỏa?  ──► BỎ QUA (0 credit) ──► bước dưới
 │                                                               │
 │  agent     ──► tạo 1 run con, chạy như run thường             │
 │  parallel  ──► tạo 2–5 run con, chạy cùng lúc, chờ đủ         │
 │  approval  ──► run dừng, chờ người (mục 3.3)                  │
 │                                                               │
 │  sau mỗi bước: ghi checkpoint vào Postgres, báo tiến độ       │
 └───────────────────────────────────────────────────────────────┘
        │
        ▼
   kết thúc: câu trả lời = kết quả của bước làm việc cuối cùng ĐÃ CHẠY
             → tin nhắn chat, thông báo, webhook, trace
```

### 3.2 Từng loại bước

| Bước | Hệ thống làm | Kết quả để lại | Khi lỗi |
|---|---|---|---|
| **Run an agent** | Điền task (thay các `{{…}}` **một lượt**), tạo run con, agent đó tự gọi model và tool. | Văn bản trả lời; và các field nếu agent có structured output. | "Stop the run" → run dừng, báo lỗi. "Continue without it" → bước không có kết quả, run đi tiếp; `{{previous}}` của bước sau vẫn là kết quả gần nhất *có thật*. |
| **Run agents at the same time** | Tạo các run con cùng lúc, chờ tất cả xong. | Các câu trả lời ghép lại, mỗi phần đứng dưới **tên agent** của nó. Bước sau lấy được cả khối hoặc riêng từng agent. | "Stop the run" → run dừng. "Continue with the others" → agent lỗi bị bỏ ra, không đưa dòng lỗi nào vào task của bước sau. |
| **Ask me to approve** | Xem mục 3.3. | `approved` hoặc `rejected` (bước sau có thể đặt điều kiện trên giá trị này). | — |
| Bước bị bỏ qua | Không tạo run con. | Không có kết quả. Ghi vào danh sách "skipped" của run. | — |

Kết quả của một bước dù có chứa `{{input}}` hay `{{step_1.result}}` cũng chỉ là chữ — không bao giờ được thay lần thứ hai.

### 3.3 Bước duyệt

```
tới bước duyệt
     │
     ▼
run → waiting_approval, tạo yêu cầu duyệt + thông báo       (worker được trả lại, không tốn credit khi chờ)
     │
     ├── Approve ─────────────────────────────► run đi tiếp xuống bước dưới
     │
     ├── Reject (+ ghi chú, tối đa 1.000 ký tự)
     │        ├─ có "If rejected → Redo from step X" ─► bước X chạy lại, được đưa thêm:
     │        │                                           • câu trả lời trước của nó
     │        │                                           • ghi chú của người duyệt
     │        │                                         rồi các bước sau X chạy lại, tới bước duyệt → hỏi lại
     │        │                                         (tối đa 5 vòng; quá thì run dừng)
     │        └─ không có ─────────────────────────────► run dừng: "was not approved"
     │
     └── không ai trả lời
              ├─ nửa thời gian chờ ──► một thông báo nhắc (đúng một lần)
              └─ hết thời gian ──────► run dừng với lỗi. KHÔNG tự duyệt, KHÔNG tự làm lại.
```

- Người duyệt thấy gì: câu hỏi bạn viết; nếu để trống thì thấy **kết quả của bước phía trên**.
- Duyệt ở đâu: ngay trong Chat, trang run, trang Approvals, hoặc từ thông báo.
- Thời gian chờ: 10 phút / 1 giờ (mặc định) / 4 giờ / 24 giờ.
- Ghi chú chỉ được giữ khi **từ chối**.
- Run đang chờ duyệt **không chiếm chỗ** trong giới hạn chạy đồng thời của gói. Đổi lại, một agent chỉ được có **10 run đang chờ** cùng lúc; run thứ 11 kết thúc ngay với `TOO_MANY_WAITING`.

### 3.4 Người dùng thấy gì khi run đang chạy

| Ở đâu | Thấy gì |
|---|---|
| Chat | Danh sách bước chạy dần: đang chạy / xong / lỗi / "Step 2 · skipped (condition not met)". Tới bước duyệt thì hiện thẻ duyệt có ô ghi chú. |
| Trang run | Từng bước với trạng thái, run con của nó (mở ra xem task và kết quả), bước bị bỏ qua ghi "Skipped — condition not met" kèm điều kiện của nó. |
| Trang Approvals / chuông | Yêu cầu đang chờ, và lời nhắc. |

### 3.5 Hai kiểu "duyệt" — đừng nhầm

| | **Ask me to approve** (bước) | **Ask before using a tool** (thẻ trong Config của agent thường) |
|---|---|---|
| Ở đâu | Một bước trong agent có các bước | Agent thường, tab Config |
| Dừng khi nào | Giữa hai bước, để người xem kết quả | Ngay trước khi agent gọi một tool đã đánh dấu (gửi mail, thanh toán, xóa…) |
| Cài thế nào | Thêm bước | Đánh dấu vào các tool của agent; không đánh dấu tool nào = tắt |
| Từ chối / hết hạn | Run dừng hoặc làm lại bước trên | Tool đó không chạy, agent đi tiếp không có nó |

Agent đang đánh dấu tool cần hỏi thì **không làm bước được**, không chạy batch, không gọi qua MCP / A2A — ở những nơi đó không có ai trả lời. Agent không có tool nào thì thẻ chỉ ghi một dòng "không có gì để hỏi". Gỡ tool khỏi agent thì việc hỏi cho tool đó tự tắt.

(Trước 2026-10-13 thẻ này tên là "Approval Workflow", có công tắc bật được cả khi agent không có tool — khi đó nó không hỏi gì nhưng vẫn chặn agent khỏi mọi nơi kể trên.)

## 4. Tiền (credit)

- Run cha tốn **0 credit**. Mỗi run con tự trả như một run thường; tổng nằm trên run cha.
- Bước bị bỏ qua: 0 credit. Bước duyệt: 0 credit.
- Bước làm lại sau khi bị từ chối: **trả lại lần nữa**.
- Bước Deep Research: giá nhân theo độ sâu (ví dụ Quick ×5).
- Ước tính trong trình soạn = mỗi bước tính một lần — tức là mức **nhiều nhất của một lượt** không có vòng làm lại.

## 5. Ba ví dụ đi hết luồng

### 5.1 Viết nháp → tôi duyệt → hoàn thiện

| Bước | Cấu hình |
|---|---|
| 1. Draft | Writer, task `{{input}}` |
| 2. Ask me to approve | Không câu hỏi; If rejected → Redo from step 1; chờ 1 giờ |
| 3. Publish | Reviewer, task `Prepare this for publishing: {{previous}}` |

Chạy thật: gửi yêu cầu → bước 1 viết → run chờ → Reject với ghi chú "Make it one short sentence." → bước 1 viết lại (task có bản nháp cũ + ghi chú) → hỏi lại → Approve → bước 3 chạy → xong. **3 credit** (bước 1 hai lần, bước 3 một lần).

### 5.2 Phân loại → chỉ một agent trả lời

| Bước | Cấu hình |
|---|---|
| 1. Classify | Ticket Classifier (structured: `category`) |
| 2. Billing | Only when step 1 · category **is** `billing` |
| 3. Technical | Only when step 1 · category **is** `technical` |

| Yêu cầu | Bước chạy | Bỏ qua | Credit |
|---|---|---|---|
| "Hóa đơn bị trừ hai lần" | 1, 2 | 3 | 2 |
| "App báo lỗi 500" | 1, 3 | 2 | 2 |
| "Có giảm giá cho nhóm 50 người không?" | 1 | 2, 3 | 1 |

Lưu ý dòng cuối: không nhánh nào khớp thì câu trả lời của run là kết quả của bước 1 (JSON của bộ phân loại). Muốn có câu trả lời cho "các trường hợp còn lại", thêm bước 4 với điều kiện `category is other`.

### 5.3 Hai agent cùng lúc → một bản tổng hợp

| Bước | Cấu hình |
|---|---|
| 1. Run agents at the same time | Writer: "Name one benefit of {{input}}" · Reviewer: "Name one risk of {{input}}" |
| 2. Summary | Writer, task `Bring these together: {{previous}}` |

Task mà bước 2 nhận được:

```
Bring these together:

LangStack · Writer:
<câu trả lời của Writer>

LangStack · Reviewer:
<câu trả lời của Reviewer>
```

**3 credit.**

## 6. Khi có sự cố

| Tình huống | Điều xảy ra |
|---|---|
| Worker chết giữa một bước | Run vẫn `running`; khóa của run hết hạn sau 90 giây, rồi tác vụ quét (chạy mỗi phút) giao lại run. Bước đã xong **không chạy lại**; bước đang dở được hoàn credit và chạy lại. |
| Cùng một run bị giao hai lần | Chỉ một bên giữ được khóa Redis; bên kia rời đi. |
| Bấm duyệt hai lần | Chỉ lần đầu có hiệu lực. |
| Sửa các bước khi một run đang chạy hoặc đang chờ | Run đó đi tiếp theo bản các bước lúc nó bắt đầu. |
| Agent của một bước bị xóa sau khi lưu | Bước đó lỗi; xử lý theo "If this step fails". (Bình thường không xóa được agent đang là bước: 409 `AGENT_IS_A_STEP`.) |
| Hết credit giữa chừng | Bước đó lỗi vì không giữ được credit; các bước trước đã trả tiền. |
| Một bước bị làm lại mãi | Tối đa 5 lần mỗi bước, 50 lượt bước mỗi run, 35 phút chạy (thời gian chờ duyệt không tính). |
| Kết quả một bước quá dài | Giữ nguyên trong run; chỉ 24.000 ký tự đầu được đưa vào task của bước sau, có ghi rõ đã cắt bao nhiêu. |

## 7. Những gì không áp dụng cho agent có các bước

Agent loại này không có prompt, model, tool, knowledge hay memory của riêng nó — các agent trong bước mới có. Vì vậy Playground, Knowledge, Memory, Examples, A/B test, Auto-Optimize, đính kèm file và Deep Research *trên chính run cha* đều bị từ chối. Lịch sử chat không được đưa vào các bước: mỗi tin nhắn là một run mới.

Vẫn dùng được: Chat, Run, lịch, webhook, batch, widget, phiên bản, xuất / nhập, đưa lên marketplace và clone (kèm bản sao các agent của bước), eval (trừ agent có bước duyệt).

## 8. Code nằm ở đâu

| Việc | File |
|---|---|
| Luật tham chiếu và phép so (hàm thuần) | `backend/app/core/pipeline_refs.py` |
| Kiểm tra các bước khi lưu | `backend/app/schemas/pipeline.py` |
| Đồ thị chạy các bước (LangGraph) | `backend/app/core/pipeline_graph.py` |
| Chạy run, khóa Redis, tiếp tục sau sự cố | `backend/app/workers/pipeline_runner.py` |
| Hết hạn duyệt, lời nhắc, giới hạn run chờ | `backend/app/workers/tasks.py` |
| Ước tính credit | `backend/app/core/run_cost.py`, `POST /agents/steps/estimate` |
| Trình soạn bước | `frontend/app/components/agent/StepsForm.vue`, `components/agent/steps/*` |
| Số bước ↔ mã bước, câu mô tả, lỗi bằng lời | `frontend/app/utils/pipelineRefs.ts` |
| Các mẫu khởi đầu | `frontend/app/utils/stepRecipes.ts` |
| Hiển thị bước trên trang run | `frontend/app/components/run/PipelineSteps.vue` |
