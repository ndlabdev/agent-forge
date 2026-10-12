# Agent nhiều bước — Plan (bản 3)

> Created: 2026-10-12 · Bản 3 thay bản 2 cùng ngày.
> Điều kiện mới: **sản phẩm chưa deploy, chưa có người dùng thật** → không cần giữ tương thích, không cần chuyển đổi từng bước.
> Trạng thái: **P0–P6 XONG** (2026-10-12) — không còn workflow; chỉ còn agent; trang agent và thanh bên đã gom nhóm; Versions, Export/Import, Marketplace/Clone, Evals dùng được cho agent nhiều bước.
> Nền: nhánh `feat/langchain-stack` (executor LangGraph, step approval), chưa commit.

## 1. Quyết định

**Bỏ hẳn khái niệm workflow. Chỉ còn agent; một agent có thể có nhiều bước.**

Bản 2 đề xuất "bọc" workflow bằng một run cha và giữ hai bảng song song, vì phải bảo vệ dữ liệu và hành vi đang chạy. Khi không có gì phải bảo vệ, cách đó là chọn sai: nó giữ lại đúng vấn đề lớn nhất đã phân tích (hai bảng cùng mô tả một lần chạy) chỉ để tiết kiệm công viết lại code mới viết hai ngày trước.

Bản 3 đi thẳng tới thiết kế đích:

- Các bước nằm **trên agent** (`agents.pipeline`). Không còn bảng `workflows`.
- Một lần chạy agent nhiều bước **là một run** (`Run.mode = "pipeline"`). Không còn bảng `workflow_runs`.
- Mọi lối vào của agent (chat, lịch, webhook, widget, MCP/A2A, batch, agent gọi agent) dùng được cho agent nhiều bước, vì chúng vốn làm việc với run.

Ước lượng: **3,5–4,5 tuần** cho một người. Con số này ngang bản 2 nhưng kết quả gọn hơn: một bảng trạng thái, và xóa được khoảng 4.500 dòng code workflow (2.900 backend, 3.250 frontend trừ phần dùng lại).

## 2. Mô hình sau khi sửa

### 2.1 Dữ liệu

| Thay đổi | Ý nghĩa |
|---|---|
| `agents.pipeline` (JSONB, nullable) | Danh sách bước. Có giá trị = agent nhiều bước |
| `Run.mode = "pipeline"` | Run này chạy các bước của agent, không chạy vòng lặp model |
| `runs.pipeline` (JSONB, nullable) | Của run pipeline: bản chụp các bước lúc bắt đầu, bước hiện tại, tổng credit và chi phí của các run con |
| `runs.pipeline_step` (thay `workflow_step`) | Của run con: nó thuộc bước nào |
| Run con | `parent_run_id` = run pipeline, `root_run_id`, `depth + 1` (các trường agent-gọi-agent đang dùng) |
| `approval_requests` | Quay về chỉ có `run_id`: yêu cầu duyệt của một bước gắn vào run pipeline |
| Xóa | Bảng `workflows`, `workflow_runs`; cột `runs.workflow_run_id`, `approval_requests.workflow_run_id` |

Checkpoint của LangGraph dùng id của run pipeline làm `thread_id`.

### 2.2 Luồng chạy

```
lối vào bất kỳ → Run(agent)
  └─ _execute_inner: tải run + agent
       ├─ agent.pipeline rỗng  → đường hiện tại (vòng lặp model), không đổi
       └─ agent.pipeline có    → pipeline_runner.execute(run)        ← phiên DB ngắn
             ├─ mỗi bước agent → Run con → _execute_inner (đường hiện tại)
             ├─ hết bước       → run: success/error, result = kết quả bước cuối → after_run(run)
             └─ bước chờ duyệt → run: waiting_approval + ApprovalRequest(run_id)
                                 quyết định → resume_agent_run (đường có sẵn) → chạy tiếp từ checkpoint
```

### 2.3 Sáu quy tắc

1. **Một nguồn sự thật:** trạng thái của lần chạy nằm trên `Run`. Checkpoint chỉ giữ dữ liệu giữa các bước.
2. **Run pipeline không mang chi phí.** `credits_used = 0`, `total_cost = 0`, không giữ credit. Run con tự trả. Tổng để hiển thị nằm trong `runs.pipeline`.
3. **Run pipeline không tính vào giới hạn đồng thời**; run con tính như hiện nay.
4. **Vào lại được ở mọi trạng thái.** Task được giao lại, sweeper, hay resume sau duyệt đều gọi cùng một hàm; hàm tự đối chiếu rồi chạy tiếp. Việc sau-khi-xong (thông báo, webhook callback, chốt tin nhắn chat) chịu được chạy hai lần.
5. **Không lồng nhau:** bước chỉ trỏ tới agent một bước, cùng phạm vi (cùng tổ chức, hoặc cùng chủ nếu là cá nhân).
6. **Nơi không tạm dừng được** (được agent khác gọi, tool deep research) thì bước chờ duyệt là lỗi rõ ràng.

## 3. Các vấn đề cốt lõi của bản 2 được xử lý thế nào

| # | Vấn đề | Trong bản 3 |
|---|---|---|
| C1 | Hai bảng cùng mô tả một lần chạy | **Biến mất**: chỉ còn `Run` |
| C2 | `_execute_inner` giữ một kết nối DB suốt run, trộn logic riêng của agent | Vẫn phải làm: tách phần sau-khi-xong thành hàm dùng chung; đường pipeline dùng phiên ngắn. Không còn rủi ro production |
| C3 | Chạy lại run đang dở chưa được hỗ trợ | Vẫn phải làm cho run pipeline (quy tắc 4). Run thường giữ nguyên |
| C4 | Nơi không tạm dừng được | Quy tắc 6 |
| C5 | Tiền, hiển thị chi phí | Quy tắc 2; API của run trả thêm tổng từ `runs.pipeline`; phiên chat cộng theo tổng đó |
| C6 | Giới hạn va nhau | Quy tắc 3; run con của pipeline không tính vào `MAX_CHILD_RUNS` của agent-gọi-agent; reaper bỏ qua run pipeline còn run con sống và dùng `timeout_at` theo ngân sách pipeline |
| C7 | Workflow không có tổ chức | **Biến mất**: bước nằm trên agent, agent đã có tổ chức. Quy tắc 5 giữ cho việc trả tiền nhất quán |
| C8 | Agent "hai mặt" | Vẫn còn, là chi phí chính của thiết kế: chặn và ẩn tính năng không áp dụng (mục 6) |
| C9 | Đầu vào, đầu ra | Từ chối file đính kèm; chat không mang lịch sử (quyết định 2); bong bóng chat hiện tiến độ theo bước |
| C10 | Trace, thống kê | Trace đi theo cây run cha–con có sẵn (bỏ span `workflow` riêng); thống kê trung bình loại run pipeline |
| — | Evals, A/B test, Auto-Optimize gọi thẳng engine | Chặn cho agent nhiều bước (quyết định 4) |

## 4. Giữ, viết lại, xóa

| Phần | Số phận |
|---|---|
| `core/workflow_graph.py` (graph, các loại bước, step approval) | **Giữ**, đổi tên thành `pipeline_graph.py`; gần như không sửa |
| `core/checkpointer.py` | **Giữ nguyên** |
| `workers/workflow_runner.py` | **Viết lại** thành `pipeline_runner.py` làm việc trên `Run`: bỏ `_finish`/`_pause` trên `WorkflowRun`; giữ lease, id run con tất định, xử lý run mồ côi, sweeper |
| `tests/test_workflow_exec_pg.py` (61 ca) | **Chuyển** sang chạy qua `_execute_inner` với agent nhiều bước; bỏ tham số `legacy` |
| Frontend `workflow/RunSteps.vue`, `PendingApproval.vue`, `Form.vue` (editor bước) | **Giữ**, chuyển vào trang agent và trang run |
| Trace gom theo workflow (span `workflow`, `export_workflow_run`) | **Xóa**: cây cha–con của run đã cho đúng kết quả |
| Executor cũ trong `tasks.py` (~370 dòng), `WORKFLOW_ENGINE` | **Xóa** |
| `api/v1/workflows.py`, `api/admin/workflows.py`, `api/admin/workflow_runs.py`, model và schema workflow | **Xóa** (schema bước chuyển sang `schemas/pipeline.py`) |
| Frontend: trang `/workflows/**`, admin workflows, mục thanh bên | **Xóa** |
| Migration của nhánh hiện tại | Không sửa cái đã chạy trên DB dev; thêm migration mới để đổi và xóa |

Khoảng một phần ba việc làm hai ngày qua (runner trên `WorkflowRun`, approval gắn `workflow_run_id`, trace theo workflow, trang workflow run) sẽ được viết lại hoặc bỏ. Phần lõi (graph, checkpoint, cơ chế resume, step approval, khối Steps) dùng lại.

## 5. Các phase

| Phase | Việc | Ước lượng | Xong khi |
|---|---|---|---|
| P0 ✅ | Commit nhánh hiện tại. Tách phần sau-khi-xong của `_execute_inner` thành `_finish_run`, có test | xong | Toàn bộ test hiện có vẫn xanh |
| P1 ✅ | **Lõi backend:** schema mới; `pipeline_runner` trên `Run`; đường pipeline trong `_execute_inner`; tạm dừng và resume; sweeper; bộ test mới | xong | 28 ca test xanh; kill worker thật và duyệt trong chat chạy đúng trên stack dev |
| P2 ✅ | **API và giao diện chính:** `POST/PUT /agents` nhận `pipeline`; tab Steps; trang run; chat có tiến độ theo bước, thẻ duyệt, tổng chi phí | xong | E2E trong trình duyệt trên tài khoản chính đạt |
| P3 ✅ | **Các lối vào còn lại:** lịch, webhook, widget, MCP/A2A, batch, agent gọi agent; chặn tính năng không áp dụng | xong | Lịch, webhook, widget, batch chạy thật trên stack dev; mỗi tính năng bị chặn có test |
| P4 ✅ | **Dọn:** chuyển 10 workflow trong DB dev thành agent nhiều bước; xóa code, bảng, trang workflow; tài liệu | xong | Không còn chữ "workflow" ở giao diện người dùng; `grep` code chỉ còn trong migration cũ |
| P5 ✅ | **Đơn giản hóa trang agent và thanh bên** — gom nhóm, không bỏ tính năng nào | xong | Trang agent hiện 7 tab thay vì 19; thanh bên 7 mục thay vì 12 |

Tổng P0–P4: **3,5–4,5 tuần**.

**Cổng sau 3 ngày đầu của P1:** run pipeline chạy được từ đầu tới cuối, tạm dừng và resume được, kill giữa chừng chạy tiếp được. Nếu tới lúc đó việc vào lại `_execute_inner` (quy tắc 4) vẫn chưa ổn định, dừng lại và báo trước khi làm tiếp.

### Kết quả P0 (2026-10-12)

- Nhánh `feat/langchain-stack` đã commit (`b9c2865` code, `fcd00f8` tài liệu); chưa push.
- `tests/test_run_finish_pg.py`: 5 ca trên Postgres thật, vòng lặp agent chạy thật với model `loadtest-fake`. Viết **trước** khi sửa, để ghi lại hành vi hiện tại:
  run thành công được lưu, trừ đúng 1 credit, `done` là sự kiện cuối và được gửi **sau** khi đã commit; tin nhắn chat được điền; run lỗi được hoàn credit và vẫn có thông báo; file upload được dọn; run đã xong không chạy lại.
  Thứ tự việc sau khi xong được ghi cứng: thống kê agent → memory → thông báo → webhook callback → gửi trace.
- `_finish_run(...)` trong `workers/tasks.py`: 54 dòng cuối của `_execute_inner` chuyển nguyên vào hàm này, thêm đúng một tham số mới `store_memory` (mặc định giữ hành vi cũ). `_execute_inner` gọi nó ở chỗ cũ.
- Sau khi tách: 882 test xanh có Postgres, 818 không có. Trên stack dev: gửi một tin nhắn chat thật qua giao diện → run thành công, trừ 1 credit, số run của agent tăng 1, có thông báo, trace lên LangSmith.
- Phát hiện khi đọc kỹ, cần cho P1: `_finalize_chat_message` cộng `message_count` của phiên mỗi lần gọi → đường pipeline vào lại lần hai phải kiểm tra tin nhắn đã được điền chưa trước khi gọi `_finish_run`.

### Kết quả P1 (2026-10-12)

**Đã làm**

- Migration `w5p6i7p8e9l0`: `agents.pipeline`, `runs.pipeline`, `runs.pipeline_step`.
- `workers/pipeline_runner.py`: run của agent nhiều bước chạy các bước như một graph có checkpoint, `thread_id` là id của run. Không còn bảng thứ hai.
- `_execute_inner`: sau các kiểm tra chung (run đã xong, agent bị xóa, người dùng bị khóa), agent có `pipeline` được chuyển sang runner và **trả kết nối DB** trước khi các bước chạy. Không chọn model, không giữ credit.
- Tạm dừng dùng đúng đường có sẵn: run → `waiting_approval`, `ApprovalRequest(run_id)`, `resume_state.pending.approval_id`; `POST /approvals/{id}/decide` → `resume_agent_run` → `_claim_paused_run` → runner. Không sửa các hàm đó.
- Run kết thúc qua `_finish_run` (P0): tin nhắn chat, thống kê agent, thông báo, webhook callback, trace. Chi phí của lượt chat lấy từ tổng các bước (`chat_cost`).
- Sweeper `resume_stale_pipeline_runs` (60 giây): run `running` không có lease, hoặc `pending` quá 5 phút → `run_agent_task`; quá 5 lần thì kết thúc bằng lỗi.
- Dọn checkpoint giờ xét cả bảng `runs` (trước đó chỉ xét `workflow_runs`, nên checkpoint của run pipeline đang chạy sẽ bị coi là mồ côi và bị xóa).
- Sửa hai lỗi có sẵn gặp trên đường: `run.status.value` trên một chuỗi (hoạt động tổ chức "run xong" chưa bao giờ được ghi vì lỗi này bị nuốt; lỗi tin nhắn chat khi run không có `error_message`).

**Kiểm chứng**

- `tests/test_pipeline_exec_pg.py`: 28 ca trên Postgres thật, vào qua `_execute_inner` như mọi run. Gồm: các bước và sự kiện; run không mang chi phí, tổng nằm trong `runs.pipeline`; một ca **không giả gì bên dưới** (các bước chạy model `loadtest-fake` thật): trừ đúng 4 credit, tổng `runs.credits_used` = 4, bốn giao dịch `deduction`; agent một bước vẫn chạy vòng lặp model; lồng nhau bị từ chối; task bị hủy rồi giao lại chạy tiếp không lặp bước; bước xong trước khi mất kết nối được dùng lại; run con mồ côi được hoàn credit; executor thứ hai rời đi; sweeper; tạm dừng, duyệt, từ chối, quay lại, hết hạn; nơi không tạm dừng được thì lỗi rõ ràng; sửa agent khi run đang chờ không đổi run; lượt chat được điền đúng một lần dù run kết thúc ở task khác; checkpoint của run đang chờ không bị dọn.
- Toàn bộ: 910 test xanh có Postgres, 818 không có.
- **Trên stack dev, tài khoản chính, qua giao diện chat hiện có (chưa sửa frontend):** hai agent "LangStack · Announce (multi-step)" và "LangStack · Draft & approve (multi-step)" (cột `pipeline` đặt bằng SQL vì chưa có API).
  - Chat thường: 16 giây, 4 run con, trừ 4 credit, tin nhắn có kết quả và chi phí của các bước.
  - `docker kill` worker giữa bước song song: tự chạy tiếp sau 134 giây, bước 1 không chạy lại, hai run dở được hoàn credit, trừ đúng 4 credit, tin nhắn chat được điền.
  - Bước chờ duyệt: thẻ duyệt có sẵn của chat hiện ra, bấm Approve → chạy tiếp → xong; trừ 2 credit.

**Chưa làm, chuyển sang phase sau**

- Giao diện còn thô: chat chỉ hiện "Thinking…" trong lúc chạy và thẻ duyệt ghi `pipeline_approval` kèm JSON (P2).
- Chưa có API tạo/sửa các bước; chưa kiểm tra "bước chỉ trỏ tới agent một bước, cùng phạm vi" lúc lưu — mới có chặn lúc chạy (P2).
- Run pipeline vẫn tính vào giới hạn đồng thời; run con của nó vẫn tính vào `MAX_CHILD_RUNS` khi được agent khác gọi (P3).
- Code workflow cũ vẫn còn và vẫn chạy song song (P4).

### Kết quả P2 (2026-10-12)

**Backend**

- `schemas/pipeline.py`: định nghĩa bước chuyển về đây (workflow tạm thời import lại).
- `POST /agents` nhận `pipeline` (khi đó không cần `system_prompt`); `PUT /agents/{id}` thay được các bước. Loại agent cố định từ lúc tạo: không thêm bước cho agent thường, không xóa hết bước của agent nhiều bước.
- Kiểm tra khi lưu: mỗi bước chỉ trỏ tới agent một bước, đang hoạt động, cùng chủ và cùng tổ chức; không trỏ tới chính nó; agent đang là bước của agent khác thì không được có bước.
- Agent và danh sách agent trả các bước kèm tên agent (một truy vấn cho cả danh sách). Trang run trả `pipeline_view` (các bước, bước hiện tại, tổng credit và chi phí) và `child_runs` (bản rút gọn, kết quả cắt 600 ký tự).
- Chặn: export, import, đặt public và clone agent nhiều bước (các bước trỏ tới agent của chủ nó).

**Frontend**

- New agent → "Agent with steps": đặt tên, thêm bước, tạo.
- Trang agent nhiều bước: tab **Steps** (editor bước); ẩn Playground, Configuration, Knowledge, Examples, Memory, Versions, A/B Tests, Evals, Optimize.
- Ô chọn agent trong editor không liệt kê agent nhiều bước.
- Thẻ agent có nhãn "N steps".
- Chat: danh sách bước đang chạy/xong trong câu trả lời; thẻ duyệt hiện câu hỏi (không còn JSON); kết quả cuối và chi phí của các bước.
- Trang run: khối Steps với trạng thái và run con của từng bước; tổng credit và chi phí lấy từ các bước.
- Run con của một bước không còn bật pop-up; thông báo duyệt ghi tên agent và câu hỏi.

**Rà soát trước khi commit — đã sửa**

- "Không có bước" phải là SQL `NULL`: các test dùng SQLite thay kiểu cột JSONB trên toàn tiến trình, làm cấu hình `none_as_null` mất tác dụng và `pipeline IS NULL` sai. API giờ ghi `null()` tường minh.
- Clone một agent nhiều bước đang public sẽ ra một bản sao hỏng (không có bước) → chặn public và clone.
- Trang run trả nguyên kết quả của tới 300 run con → chỉ trả bản xem trước.

**Kiểm chứng**

- `tests/test_pipeline_api_pg.py`: 11 ca. Toàn bộ: 927 test xanh có Postgres, 818 không có. ESLint các file đã sửa: 0 lỗi; `nuxt typecheck`: 0 lỗi.
- E2E trong trình duyệt trên tài khoản chính (agent **LangStack · Release note (steps)**, tạo bằng giao diện): tạo agent có bước; trang agent chỉ còn 11 tab áp dụng; sửa bước ở tab Steps; ô chọn agent không có agent nhiều bước; thẻ ở danh sách có "3 steps"; chat hiện bước → thẻ duyệt có câu hỏi → Reject quay lại bước 1 → Approve → câu trả lời; trang run có khối Steps và "3 credits". Không lỗi console.

**Chưa làm**

- Tên bước trong chat mới là "Step N", chưa có tên agent.
- Mục Workflows trên thanh bên vẫn còn (P4).

### Kết quả P3 (2026-10-12)

**Các lối vào** — không cần sửa đường chạy: tất cả tạo run rồi vào `_execute_inner`. Đã chạy thật trên stack dev với agent hai bước **LangStack · Two-step (entry points)**:

| Lối vào | Kết quả |
|---|---|
| Lịch chạy | Beat tạo run khi tới hạn → `success`, 2 credit, run mang `schedule_id` |
| Webhook (token, không đăng nhập) | `201` → run `success`, 2 credit |
| Widget công khai (không đăng nhập) | `201` → run `success`, 2 credit |
| Batch (2 input) | 2 run `success`, mỗi run 2 credit |
| Chat, Run | Đã kiểm ở P1, P2 |
| MCP / A2A, agent gọi agent | Có luật và test đơn vị (dưới đây); **chưa chạy thật** |

**Luật thêm**

- `get_single_step_agent` (deps): Playground, Evals, A/B test, Auto-Optimize, Examples, Memory, Versions, Knowledge của agent, và bản nháp Deep Research trả `400 NOT_FOR_MULTI_STEP_AGENT` cho agent nhiều bước.
- Sửa agent nhiều bước: không nhận prompt, model, tool, approval, collaboration, output schema, guardrails.
- Run của agent nhiều bước: chỉ nhận text (không file, không chế độ Deep Research); kiểm tra trước đủ credit cho số bước agent.
- Không xóa được agent đang là bước của agent khác (`409 AGENT_IS_A_STEP`, nêu tên).
- Agent có bước chờ duyệt không được làm collaborator, và bị từ chối qua MCP/A2A (không ai ở đầu kia duyệt được).
- Agent-gọi-agent: run con của các bước không tính vào giới hạn 3 run con (chi phí vẫn tính).
- Webhook callback có thêm `steps` (bước hiện tại, tổng bước, credit, chi phí).

**Giao diện:** agent nhiều bước có ô nhập chỉ-text ở Chat và tab Run (ẩn đính kèm, Deep Research, debug).

**Quyết định khác với plan:** run nhiều bước **vẫn tính** vào giới hạn chạy đồng thời. Các run đang chờ duyệt vốn đã được tính có chủ đích, và phép đếm này bị chép ở sáu nơi; đổi luật ở đây mang rủi ro lớn hơn lợi ích.

**Rà soát trước khi commit — đã sửa:** sự kiện `approval_needed` mang nguyên câu hỏi (có trích kết quả bước trước) lên kênh của run, mà kênh đó cấp cho cả widget công khai → sự kiện không còn mang nội dung, người duyệt đọc từ yêu cầu duyệt; hai truy vấn "agent này là bước của ai" giới hạn theo chủ sở hữu.

**Kiểm chứng:** `test_pipeline_api_pg.py` 23 ca; toàn bộ 939 test xanh có Postgres, 818 không có; lint và typecheck 0 lỗi.

### Kết quả P4 (2026-10-12)

**Trước khi xóa:** backup toàn bộ DB dev (`~/agentforge-backups/2026-10-12-before-workflow-removal-final.dump`, đã thử restore), và chạy thử migration trên một bản copy của DB dev trước khi chạy thật.

**Chuyển dữ liệu** — migration `w7n8o9w0f1l2` (không có downgrade: muốn quay lại thì restore backup):

| | Trước | Sau |
|---|---|---|
| Agent / trong đó có bước | 130 / 4 | 140 / 14 |
| Run / trong đó là run nhiều bước | 4523 / 12 | 4581 / 70 |
| Run có run cha | 32 | 187 |
| Yêu cầu duyệt / trong đó của bước duyệt | 30 / 7 | 30 / 11 |
| Tổng credit và tổng chi phí của mọi run | 25 784 · $63.41 | không đổi |

- 10 workflow → 10 agent nhiều bước (cùng chủ, tên, mô tả, các bước). 58 workflow run → 58 run **giữ nguyên id**, kèm kết quả, thời gian, tổng credit và chi phí. 155 run của các bước → run con của run đó. 4 yêu cầu duyệt → yêu cầu của run đó.
- Run nhiều bước tự nó không tốn credit (các bước đã tính), nên tổng credit không đổi.
- Migration dừng lại nếu có workflow run nào không chuyển được, trước khi xóa bảng.
- Migration `w8s9t0e1p2t3`: các bước lưu từ thời chưa có loại bước không có `step_type` (8 agent, 51 run) → thêm `"step_type": "agent"`, để mọi nơi đọc một dạng.

**Đã xóa:** bảng `workflows`, `workflow_runs`; cột `runs.workflow_run_id`, `runs.workflow_step`, `approval_requests.workflow_run_id`; API `/workflows`, `/workflow-runs`, `/admin/workflows`, `/admin/workflow-runs`; executor cũ và các task `run_workflow`, `resume_stale_workflow_runs`, `export_workflow_trace` trong `tasks.py` (4542 → 4079 dòng); cài đặt `WORKFLOW_ENGINE`; scope API key `workflows:*`, sự kiện webhook `workflow_run.*`, quyền `workflows.manage` (không còn gì dùng; DB dev không có key nào mang các scope này); trang `/workflows/**`, hai trang admin, 9 component, mục Workflows trên hai thanh bên. Tổng: −6 350 dòng.

**Giữ và đổi chỗ:** trình soạn bước → `components/agent/StepsForm.vue`; khối các bước của run → `components/run/PipelineSteps.vue`; kiểu và validation → `types/pipeline.ts`, `validations/pipeline.ts`; `core/workflow_graph.py` → `core/pipeline_graph.py`; `WORKFLOW_CHECKPOINT_*` → `STEP_CHECKPOINT_*`. Biểu tượng của sự kiện `workflow.*` trong Activity được giữ để 2 dòng lịch sử cũ vẫn đọc được.

**Sửa thêm khi kiểm tra trên trình duyệt**

- Run chuyển từ workflow cũ: 128/155 run con không ghi bước nào tạo ra chúng → API bỏ sót chúng, và trang run báo mọi bước "Not run". Giờ API trả mọi run con trực tiếp; trang run đánh giá bước theo vị trí run dừng lại và liệt kê các run đó bên dưới các bước.
- 🐞 **Lỗi có từ trước:** API tính `is_tree_node` nhưng schema trả về bỏ mất trường này → khối cây run (delegation) không bao giờ hiện. Đã sửa; nhờ đó trang run của một bước có đường quay về run cha. Run nhiều bước không hiện cây (các bước đã liệt kê run của chúng).
- `scripts/seed_fake_data.py` tạo agent nhiều bước và run của chúng thay cho workflow (đã chạy thử trên bản copy).

**Cần biết**

- 3 agent chuyển từ workflow tạo ngày 2026-03-04 ("Code Review & Report", "Data Analysis Pipeline", "Research & Summarize Pipeline" — mỗi tên có một bản khác tạo ngày 03-17 chạy bình thường) có bước trỏ tới agent **của tài khoản khác**. Lịch sử của chúng vẫn xem được, nhưng chạy mới bị từ chối: "A step names an agent that isn't available to this agent", 0 credit. Sửa bằng cách chọn lại agent trong tab Steps, hoặc xóa.
- Trace: run nhiều bước và run của các bước chung một trace như mọi run cha–con; span gốc "workflow …" không còn.

**Kiểm chứng:** 883 test xanh có Postgres, 815 không có (gồm migration chạy trên DB test); lint không có lỗi mới; typecheck 0 lỗi. Trên trình duyệt, tài khoản chính: thanh bên không còn Workflows, `/workflows` là trang 404; agent chuyển đổi nằm trong danh sách và mở được tab Steps; run cũ (có và không có bước ghi lại) đọc được; trang duyệt cũ đọc được; chạy mới "LangStack · Announce (parallel review)" từ chat → `success`, 4 run con, 4 credit; 0 lỗi console.

### Kết quả P5 (2026-10-12)

Nguyên tắc: **gom nhóm, không xóa** — không trang, đường dẫn hay `#tab` nào đổi; chỉ đổi cái gì hiện sẵn.

**Trang agent** (19 tab phẳng → 5 nhóm; mặc định thấy 7 tab, agent nhiều bước thấy 4):

| Nhóm | Tab | Mặc định |
|---|---|---|
| Use | Run, Chat, Batch | luôn mở |
| Build | Steps *hoặc* Configuration, Knowledge, Playground, Versions | luôn mở |
| Improve | Examples, Memory, Evals, A/B Tests, Optimize | đóng |
| Automate & share | Schedules, Webhooks, Widget, Connect, Team | đóng |
| Monitor | Monitoring, Alerts | đóng |

Nhóm chứa tab đang xem luôn mở (link `#evals` mở thẳng nhóm Improve). Nhóm nào bạn mở thì được nhớ trong trình duyệt, dùng chung cho mọi agent. Nhóm không có tab nào (theo gói, hoặc agent nhiều bước) thì ẩn.

**Thanh bên** (12 mục → 7): Dashboard, Agents, Runs, **Library** (Knowledge Bases, Custom Tools, MCP Servers, Prompt Library), Marketplace, **Insights** (Analytics, Activity, Alerts), Developers. Nhóm tự mở khi bạn đang ở một trang bên trong nó; khi thanh bên thu gọn, rê chuột vào nhóm sẽ hiện danh sách; ô tìm kiếm (⌘K) vẫn tìm thấy mọi trang.

**Kiểm chứng** (trình duyệt, tài khoản chính): mở nhóm và đi tới trang con; tải thẳng `/analytics` mở nhóm Insights; ⌘K tìm "MCP"; tab giữ nguyên sau khi tải lại; link `#evals`; agent nhiều bước không có nhóm Improve; thanh bên thu gọn và bề ngang điện thoại; 0 lỗi console. Lint và typecheck 0 lỗi.

### Kết quả P6 (2026-10-12)

Ba commit: `09bab7d` (Versions), `95edc33` (Export/Import, công khai, Clone), và commit Evals.

| Tính năng | Cách làm |
|---|---|
| **Versions** | Cột `agent_versions.pipeline` (migration `w9v0e1r2s3n4`). Sửa bước → lưu một phiên bản. Khôi phục kiểm tra lại các agent trong bước còn dùng được không. Phiên bản lưu trước khi có cột này: khôi phục phần còn lại, giữ nguyên các bước. |
| **Export / Import** | File mang theo các agent trong bước (`step_agents`), bước trỏ tới khóa trong file — không có id nào của tài khoản gốc. Import tạo các agent đó và agent nhiều bước trong một giao dịch; file thiếu agent bị từ chối và không tạo gì. |
| **Marketplace / Clone** | Agent nhiều bước công khai được. Clone tạo bản sao riêng tư của từng agent trong bước cho người clone. **Công khai nghĩa là chia sẻ cả prompt và cài đặt của các agent trong bước** — trình soạn bước ghi rõ điều này cạnh công tắc. |
| **Evals** | Mỗi case là một run nhiều bước bình thường (run cha + run của từng bước), chấm trên câu trả lời cuối. Ước tính = tổng giá các bước × số case. Run của eval không tính vào thống kê agent, không gửi thông báo, không gọi webhook. |

Code dùng chung cho việc "mang agent đi cùng các agent trong bước": `core/agent_bundle.py`.

**Vẫn chặn, có chủ đích:** A/B test, Auto-Optimize, Playground, Knowledge, Memory, Examples — chúng tác động lên prompt và run của *một* agent; dùng chúng trên từng agent trong bước.

**Sửa thêm:** link thẳng tới `#steps` bị đẩy về tab đầu khi agent chưa tải xong.

**Kiểm chứng:** 884 test xanh có Postgres, 815 không có; lint không có lỗi mới; typecheck 0 lỗi. Trên trình duyệt, tài khoản chính: sửa bước → có phiên bản, xem diff, khôi phục; export "LangStack · Announce (parallel review)" → import thành agent mới (2 agent bước được tạo theo) → chạy từ chat `success`, 4 credit; bật công khai → trang Marketplace ghi "3 steps" → clone; tạo eval suite cho "LangStack · Two-step (entry points)" và chạy thật: ước tính 4 credit, tốn đúng 4, thống kê agent và thông báo không đổi.

**Dữ liệu để lại trên tài khoản chính** (để xem): agent "LangStack · Announce (imported, P6)" và bản "(Clone)" của nó, kèm 4 bản sao của Writer/Reviewer; eval suite "P6 · final answer checks". Agent import đã được tắt công khai lại sau khi test.

### Thứ tự trong P1

1. Migration: `agents.pipeline`, `runs.pipeline`, đổi `workflow_step` → `pipeline_step`. (Xóa bảng cũ để P4.)
2. `pipeline_graph.py`: đổi tên, giữ test.
3. `pipeline_runner.py`: `execute(run)` — lease, dựng graph từ `runs.pipeline["steps"]`, ainvoke, ghi tiến độ vào `runs.pipeline`.
4. `_execute_inner`: nhận diện agent nhiều bước ngay sau khi tải run; chụp các bước vào run lần đầu; gọi runner; ánh xạ kết quả.
5. Tạm dừng: run → `waiting_approval`, `resume_state = {"pipeline": true, "pending": {"approval_id": …}}`, `ApprovalRequest(run_id)`. Nhánh pipeline trong `_prepare_resumed_run` (không đòi model, không đòi giao dịch giữ credit).
6. Sweeper: run pipeline `running` hoặc `pending` lâu mà không có lease → `run_agent_task`. Reaper: bỏ qua run pipeline có run con còn sống.
7. Chuyển 61 ca test; thêm: chạy lại run đang dở có gắn tin nhắn chat; việc sau-khi-xong chạy hai lần; analytics không đổi khi thêm run pipeline.

## 6. Agent nhiều bước dùng được gì

| Tính năng | Agent nhiều bước |
|---|---|
| Chat, Run, Steps (editor bước) | Có |
| Lịch chạy, Webhook, Widget, Connect (MCP/A2A), Batch | Có |
| Monitoring, Alerts, Team | Có |
| Được agent khác gọi (Collaboration) | Có, với giới hạn: không có bước chờ duyệt, tối đa 450 giây |
| Configuration | Chỉ tên, mô tả; model, prompt, tool thuộc về từng bước |
| Playground, Knowledge, Memory, Examples | Ẩn — thuộc về agent trong từng bước |
| A/B test, Auto-Optimize | Ẩn và chặn ở API — chúng sửa prompt của một agent |
| Evals | Có (P6): chấm câu trả lời cuối; không có case Deep Research, không kiểm tra nguồn; không chạy được khi agent có bước chờ duyệt |
| Versions, Clone, Export/Import, Marketplace | Có (P6) — agent đi cùng các agent trong bước của nó |

## 7. Giao diện và cách dùng sau khi xong

- **Thanh bên:** không còn Workflows.
- **Danh sách agent:** agent nhiều bước có nhãn và dãy bước thu gọn (như thẻ workflow hiện nay).
- **Tạo:** New agent → đặt tên → hoặc viết hướng dẫn (agent thường), hoặc mở tab Steps và thêm bước.
- **Bước:** chọn một agent thường và viết việc cần làm; bước sau dùng `{{step_N.result}}`; có bước rẽ nhánh, song song, chờ duyệt.
- **Chạy:** Chat hoặc Run. Câu trả lời hiện từng bước đang làm; tới bước chờ duyệt thì thẻ duyệt hiện tại chỗ; xong thì kết quả cuối kèm tổng chi phí.
- **Tự động:** đặt lịch, gắn webhook, nhúng widget, gọi qua MCP như agent thường.

## 8. Kiểm thử

- Test tự động trên Postgres cho P1 và P3 (harness hiện có).
- E2E trên tài khoản chính, thao tác trong trình duyệt, giữ dữ liệu, ghi kết quả vào `features/pipeline-agent-test-cases.md`: tạo, chat, duyệt và từ chối trong chat, kill worker, đặt lịch, webhook, widget, batch nhỏ, agent gọi agent nhiều bước.
- Model `gemini-3.5-flash-lite` như đợt trước.

## 9. Rủi ro

| Rủi ro | Mức | Giảm thiểu |
|---|---|---|
| Vào lại `_execute_inner` cho run pipeline sinh lỗi tinh vi (chốt hai lần, mất liên kết chat) | Cao | Cổng sau 3 ngày đầu P1; test kill ở 4 thời điểm |
| Sót một chỗ cộng chi phí hoặc đếm run | Trung bình | Run pipeline chi phí 0 theo thiết kế; test so sánh analytics |
| Sót một tính năng chưa chặn cho agent nhiều bước | Trung bình | Bảng mục 6 thành danh sách test |
| Tách `after_run` làm hỏng run thường | Trung bình | P0 làm riêng, không kèm thay đổi hành vi; 800+ test hiện có |
| Stack dev hot-reload code đang sửa | Thấp | Migration trước, code sau; không sửa migration đã chạy |
| Phạm vi phình ra ở P5 | Trung bình | P5 tách riêng, chỉ làm khi chốt |

## 10. Cần bạn quyết định

1. **Tên gọi trong giao diện:** tab "Steps" và nhãn "Multi-step" (đề xuất), hay tên khác ("Pipeline", "Quy trình")?
2. **Chat với agent nhiều bước:** mỗi tin nhắn là một lần chạy độc lập với đúng tin nhắn đó (đề xuất), hay đưa lịch sử hội thoại vào bước đầu?
3. **Bước trỏ tới agent thường có sẵn** (đề xuất: giữ như hiện nay, agent dùng lại được ở nhiều nơi), hay cho định nghĩa prompt và model ngay trong bước, không cần tạo agent riêng?
4. **Evals cho agent nhiều bước:** chặn ở bản đầu (đề xuất), hay sửa evals để chạy qua đường chung (cộng khoảng 3 ngày)?
5. **P5 — đơn giản hóa trang agent (19 tab) và thanh bên (13 mục):** làm ngay sau P4, hay để thành một đợt riêng sau khi dùng thử?
