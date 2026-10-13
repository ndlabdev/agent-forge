# Agent nhiều bước — rà soát P1→P6 và toàn bộ luồng đi

> **Cập nhật 2026-10-13:** các bước đã được làm gọn (không còn bước Condition, không còn regex, tham chiếu theo id, "chỉ chạy khi…", ghi chú khi từ chối). Mục 3.2–3.5 dưới đây đã được sửa theo; định dạng bước hiện tại nằm ở [`multi-step-agents.md`](multi-step-agents.md) §2, lý do ở [`STEPS_SIMPLIFY_PLAN.md`](../STEPS_SIMPLIFY_PLAN.md). Mục 1 là biên bản rà soát của ngày 2026-10-12 và giữ nguyên như lúc viết.

> Ngày rà soát: 2026-10-12 · Nhánh `feat/langchain-stack` · Tài liệu kỹ thuật: [`multi-step-agents.md`](multi-step-agents.md) · Plan và kết quả từng phase: [`WORKFLOW_AS_AGENT_PLAN.md`](../WORKFLOW_AS_AGENT_PLAN.md)

## 1. Kết quả rà soát

Phạm vi đã đọc lại: `core/pipeline_graph.py`, `workers/pipeline_runner.py`, `core/checkpointer.py`, phần run nhiều bước trong `workers/tasks.py` (dispatch, tạm dừng, tiếp tục, sweeper, reaper, eval), `api/v1/{agents,runs,agent_versions,marketplace,eval_harness}.py`, `core/agent_bundle.py`, `schemas/pipeline.py`, và phía client: trang agent, trình soạn bước, khối bước của run, tiến độ trong chat.

### 1.1 Lỗi tìm thấy trong lần rà soát này — đã sửa, có test

| # | Loại | Vấn đề | Sửa |
|---|---|---|---|
| 1 | Logic | Hai bước trùng `step_number` lưu được qua API. Graph dựng node theo số bước nên **mọi run của agent đó sập** ("The run stopped unexpectedly"). Giao diện tự đánh số nên không gặp; gọi API thẳng thì gặp. | Schema từ chối khi số bước trùng nhau (422). |
| 2 | Bảo mật / ổn định | Điều kiện `regex_match` chạy pattern của người dùng bằng `re` ngay trên event loop của worker. Một pattern quay lui vô hạn (`^(a+)+$`) **treo cả tiến trình worker**: mọi run đang chạy trên đó đứng, lease hết hạn. Lỗi có từ thời workflow. | Dùng thư viện `regex` với giới hạn 1 giây; quá giờ tính là "không khớp" và ghi log. `regex` được ghim trong `requirements.txt` (đã có sẵn trong image). |
| 3 | Bảo mật (lộ thông tin) | Bước lưu từ trước khi có luật "bước chỉ trỏ tới agent của chính chủ" (3 agent chuyển từ workflow cũ) trỏ tới agent của tài khoản khác. API trả **tên** agent đó cho chủ agent nhiều bước. Không chạy được, không lộ prompt — chỉ lộ tên. | Danh sách agent, chi tiết agent và chi tiết run chỉ trả tên của agent cùng chủ; còn lại là "Unknown agent". |
| 4 | Tối ưu / lạm dụng | Import một file agent nhiều bước tạo tới 51 agent trong một lần gọi, không giới hạn tần suất. | Giới hạn 10 lần/phút/người (clone vốn đã có giới hạn này). |
| 5 | Client | Tab Steps không nằm trong `KeepAlive` như các tab khác, và được dựng lại theo `updated_at` của agent. Hệ quả: **đang sửa bước mà bấm sang tab khác là mất nội dung chưa lưu**; một run kết thúc ở nền (làm đổi `updated_at`) cũng có thể xóa nội dung đang sửa. | Bọc `KeepAlive`; dựng lại theo `version` — chỉ đổi khi lưu hoặc khôi phục phiên bản. |
| 6 | Client (re-render) | Khối bước của run gọi `stateOf(step)` 5 lần và `runsOf(step)` 2 lần cho mỗi bước ở mỗi lần vẽ; trang run tự tải lại mỗi 2 giây khi đang chạy. | Tính một lần mỗi bước trong một `computed`; template chỉ đọc kết quả. |

Kiểm chứng sau khi sửa (cả hai đợt): 892 test backend xanh có Postgres; lint và typecheck frontend 0 lỗi; trên trình duyệt: nội dung chưa lưu còn nguyên sau khi đổi tab, khối bước của run hiển thị đúng, agent cũ hiện "Unknown agent".

### 1.2 Đã kiểm tra, không thấy vấn đề

- **Quyền truy cập bước:** kiểm tra hai lần — khi lưu (`_validate_pipeline`) và khi run bắt đầu (`_steps_allowed`): cùng chủ, cùng tổ chức, đang hoạt động, không có bước riêng. Run đến từ lịch, webhook, widget, MCP không qua được bước kiểm tra lúc lưu nên lần thứ hai là cần.
- **Tính tiền:** run cha không giữ và không trừ credit; mỗi run con tự giữ chỗ, tự trừ hoặc hoàn. Id run con sinh từ `(run, bước, lần chạy, nhánh, lần thử)` nên bước chạy lại không tạo run con thứ hai. Run con bị bỏ dở do worker chết được hoàn credit rồi mới thử lại (tối đa 3 lần).
- **Một executor cho một run:** lease Redis có heartbeat; mất lease thì executor tự dừng. Task trùng (Celery giao lại) rời đi ngay.
- **Tạm dừng và tiếp tục:** yêu cầu duyệt và trạng thái `waiting_approval` ghi trong cùng một giao dịch; chuyển `waiting → running` là một câu UPDATE có điều kiện nên hai task resume không cùng chạy.
- **Kênh sự kiện của run** (cũng cấp cho widget công khai): sự kiện bước chỉ mang số bước và trạng thái, không mang nội dung task, kết quả hay câu hỏi duyệt.
- **Chèn template:** `{{input}}` và `{{step_N.result}}` thay trong một lượt, nên kết quả của bước trước không thể tự chèn thêm placeholder.
- **Export:** file không chứa id nào của tài khoản gốc. **Import và clone:** tạo trong một giao dịch, hỏng thì không để lại gì.
- **Eval:** run của eval không cập nhật thống kê, không gửi thông báo, không gọi webhook; cờ này nằm trong `ContextVar` nên không lan sang task khác chạy cùng event loop.
- **Truy vấn:** tên agent trong bước lấy bằng một truy vấn cho cả danh sách; "agent này có đang là bước của agent khác không" dùng chỉ mục GIN `idx_agents_pipeline`; run con lấy theo `idx_runs_parent`.

### 1.3 Các điểm tốn credit / token — đã sửa (đợt 2, cùng ngày)

| # | Vấn đề | Sửa |
|---|---|---|
| 7 | **Vòng lặp tốn tiền.** Bước duyệt bị từ chối quay lại, hoặc điều kiện nhảy ngược, cho một vòng 2 bước chạy tới 25 lần (giới hạn cũ: 50 lượt bước cho cả run). | Mỗi bước chạy tối đa **5 lần** trong một run; lần thứ 6 run dừng với lỗi nêu rõ bước nào. Giới hạn 50 lượt bước vẫn còn cho vòng lặp dài. Ví dụ trên: 5 lần trả tiền thay vì 25. |
| 8 | **Kết quả dài đẩy sang bước sau không giới hạn** — bước sau trả tiền cho từng ký tự, ở mỗi lần gọi model. | Chỉ 24.000 ký tự đầu của một kết quả được đưa vào task của bước sau (và vào câu hỏi duyệt), kèm ghi chú đã lược bao nhiêu. Kết quả gốc giữ nguyên: run con và câu trả lời cuối không bị cắt. |
| 9 | **Eval trả tiền hai lần cho một case** khi worker chết giữa case: lần chạy lại tạo run mới, run dở vẫn được chạy tiếp và tính tiền. | Run của mỗi case có id cố định theo (eval, số thứ tự case). Chạy lại thì tiếp tục đúng run đó — bước đã xong không chạy lại — hoặc dùng luôn kết quả nếu nó đã xong. |
| 10 | Nhánh "case eval bị cắt vì hết giờ" chưa có test. | Đã có test: run kết thúc `timeout`, lease được trả, sweeper không chạy tiếp nó. |

### 1.4 Điểm còn mở — chưa sửa, cần bạn biết

| # | Điểm | Mức | Ghi chú |
|---|---|---|---|
| A | **Công khai một agent nhiều bước là chia sẻ prompt của mọi agent trong bước**, kể cả bước thêm sau khi đã công khai. | Cần quyết định | Hiện chỉ có dòng chú thích cạnh công tắc. Có thể thêm hộp xác nhận, hoặc bắt công khai lại sau khi đổi bước. |
| F | Checkpoint (bảng của LangGraph) giữ kết quả các bước dạng văn bản thường tới 7 ngày sau khi run kết thúc. | Cần biết | Cùng mức với cột `runs.result`. Xóa run hoặc tài khoản thì checkpoint được dọn ở lần prune kế tiếp (hằng ngày). |
| G | Chưa chạy thử sau PgBouncer, và chưa chạy model nào ngoài `gemini-3.5-flash-lite`. | Cần làm trước production | Pool checkpoint đã tắt prepared statement để hợp với PgBouncer transaction mode, nhưng chưa đo thật. |
| H | 3 agent chuyển từ workflow ngày 2026-03-04 trỏ tới agent của tài khoản khác: không chạy được, trình soạn bước gọi API tìm agent đó và nhận 404. | Dữ liệu cũ | Chọn lại agent trong tab Steps, hoặc xóa. |
| I | Lịch sử chat không đưa vào bước đầu: mỗi tin nhắn là một run độc lập. | Quyết định sản phẩm | |

## 2. LangGraph, LangSmith, LangChain — dùng thế này có ổn không

### LangGraph (`langgraph 1.2.14`, `langgraph-checkpoint-postgres 3.1.2`)

Dùng đúng phần nó làm tốt, và chỉ phần đó: **đồ thị trạng thái có checkpoint**. Model, tool, credit, streaming vẫn là engine của dự án.

| Điểm | Đánh giá |
|---|---|
| Mỗi bước là một node; node trả `Command(update, goto)` | Ổn. Rẽ nhánh và nhảy ngược không cần cạnh có điều kiện. |
| `durability="sync"` | Đúng lựa chọn: checkpoint ghi xong rồi mới sang bước sau, nên worker chết không mất bước đã xong. Giá: một lần ghi DB mỗi bước — nhỏ so với một lần gọi model. |
| `interrupt()` cho bước duyệt | Ổn. Node chạy lại từ dòng đầu khi resume, nên trước `interrupt()` không có tác dụng phụ nào ngoài việc ghi "đang ở bước N" (lặp lại được). |
| Song song bằng `asyncio.gather` trong một node (không dùng `Send`) | Chấp nhận được và đơn giản hơn. Node chạy lại sau sự cố thì nhánh đã xong được dùng lại nhờ id run con cố định. |
| `recursion_limit = 60` | Đủ: giới hạn thật là 50 lượt bước, đếm trong state (giới hạn của LangGraph đếm lại từ đầu sau mỗi lần resume). |
| `thread_id = run.id` | Ổn. Một run một thread; dọn theo run. |
| Bảng checkpoint do `saver.setup()` tạo, ngoài Alembic | Chấp nhận được, nhưng cần biết: nâng phiên bản thư viện có thể tự đổi schema các bảng này khi worker khởi động. Thử trên staging trước khi nâng. |
| Pool psycopg riêng, tối đa 4 kết nối mỗi tiến trình worker | Tính vào tổng kết nối Postgres: số tiến trình worker × 4, cộng với pool SQLAlchemy sẵn có. |
| Prune hằng ngày quét `SELECT DISTINCT thread_id FROM checkpoints` | Ổn ở quy mô hiện tại; khi bảng lớn nên đổi sang quét theo `runs.completed_at`. |

Hai rủi ro vận hành nên ghi nhớ:

1. **Deploy khi có run đang chờ duyệt.** Run đang chờ được dựng lại graph từ bản sao các bước của chính nó, nên sửa agent không ảnh hưởng. Nhưng nếu một bản deploy đổi *cấu trúc state* (`PipelineState`) hoặc tên node, run đang chờ có thể không tiếp tục được. Khi đổi các thứ đó: giữ tương thích, hoặc chờ các run đang chờ kết thúc (tối đa 24 giờ — hạn duyệt dài nhất).
2. **Ghim phiên bản chính xác** (đang làm). LangGraph 1.x đổi API khá nhanh; không nâng tự động.

### LangSmith

Không dùng SDK. Trace gửi qua OTLP/HTTP tới `api.smith.langchain.com/otel` như mọi đích trace khác của người dùng. Ổn, với ba lưu ý:

- LangGraph kéo theo gói `langsmith`, và gói này **tự gửi toàn bộ state của graph** nếu môi trường có `LANGSMITH_TRACING=true`. Module graph ép các biến đó về `false` lúc import và có test giữ điều này. Hệ quả phụ: không code nào khác trong cùng tiến trình dùng được SDK LangSmith, trừ khi bật `LANGGRAPH_LANGSMITH_TRACING`.
- Run nhiều bước và run của các bước chung một trace (cha–con). Run đang chờ duyệt **chưa có span gốc** trên LangSmith cho tới khi kết thúc — các run con đã xong thì có.
- Đích LangSmith của bạn đang bật "gửi nội dung" cho mọi agent. Key hiện tại là key thử; đổi trước production như bạn đã nói.

### LangChain

Chỉ dùng `langchain-text-splitters` (tách HTML theo heading) và `BaseLoader` của `langchain-core` cho knowledge base, cộng `python-docx`. Không dùng `langchain-community` (đã ngừng phát triển). Phạm vi nhỏ, không dính tới đường chạy agent — ổn.

## 3. Toàn bộ luồng đi

### 3.1 Bản đồ

```
Tạo/sửa agent ──► agents.pipeline (các bước)
                       │
   Run / Chat / Lịch / Webhook / Widget / Batch / MCP / A2A / agent khác gọi / Eval
                       │
                 runs (mode = "pipeline", credit = 0)
                       │
      tasks._execute_inner ──► pipeline_runner.execute  ── lease Redis
                       │
              pipeline_graph (LangGraph) ── checkpoint Postgres sau mỗi bước
              │        │          │            │
           agent    parallel   (chỉ khi…)   approval
              │        │          │            │
          run con   n run con   bỏ qua bước  tạm dừng ─► người duyệt ─► resume
              └────────┴──────────┴────────────┘
                       │
                _finish_run: tin nhắn chat, thông báo, webhook, trace
```

### 3.2 Tạo và sửa

| Case | Điều xảy ra |
|---|---|
| Tạo agent thường | Như cũ: có prompt, model, tool. `pipeline = NULL`. |
| Tạo agent nhiều bước | New Agent → Agent with steps. Lưu `pipeline`; prompt là dòng giữ chỗ. Loại agent cố định từ lúc tạo. |
| Bước trỏ tới agent của người khác, agent đã xóa, hoặc agent cũng có bước | 400 `INVALID_STEP_AGENT`. |
| Bước dùng kết quả của bước phía sau, của bước không tồn tại; "nếu từ chối" trỏ tới bước phía sau; bước duyệt đứng đầu; bước kiểu `condition` | 422, câu báo nêu số bước. |
| Bước dùng agent đang bật "hỏi trước khi dùng tool" | 400 `STEP_AGENT_NEEDS_APPROVAL`. |
| Viết tham chiếu theo số (`{{step_2.result}}`) | Được nhận, đổi thành id của bước khi lưu. Kéo / xóa bước không làm bước khác đổi nghĩa. |
| Gửi prompt, model, tool cho agent nhiều bước | 400 `NOT_FOR_MULTI_STEP_AGENT`. |
| Thêm bước cho agent thường, hoặc bỏ hết bước của agent nhiều bước | 400 `AGENT_KIND_FIXED`. |
| Xóa agent đang là bước của agent khác | 409 `AGENT_IS_A_STEP`, có nêu tên agent kia. |
| Sửa bước khi có run đang chạy hoặc đang chờ | Run đó đi tiếp theo bản sao các bước lúc nó bắt đầu. |
| Sửa bước | Lưu một phiên bản; xem diff và khôi phục ở tab Versions. |

### 3.3 Một run bình thường

1. API tạo `Run`. Kiểm tra trước: chỉ nhận text (không file, không Deep Research), đủ credit cho ít nhất một lượt các bước, chưa vượt giới hạn chạy đồng thời.
2. Worker nhận task → `_execute_inner` thấy agent có bước → `pipeline_runner.execute`.
3. Lấy lease `lock:pipeline_run:<id>`. Kiểm tra lại các agent trong bước. Chụp các bước vào `runs.pipeline`.
4. Dựng graph, chạy từng bước:

| Loại bước | Việc làm | Kết quả ghi lại |
|---|---|---|
| agent | Tạo run con (`parent_run_id`, `pipeline_step`) và chạy nó như một run thường: tự giữ credit, tự gọi model và tool. | Kết quả run con (và các field nếu agent có structured output). Lỗi: `on_error = stop` thì run dừng; `continue` thì bước không có kết quả và đi tiếp — `{{previous}}` của bước sau vẫn là kết quả gần nhất có thật. |
| parallel | 2–5 run con chạy cùng lúc, chờ đủ tất cả. | Ghép kết quả, mỗi phần đứng dưới tên agent của nó; agent lỗi bị bỏ ra (không đưa dòng lỗi vào prompt bước sau). Có agent lỗi và `stop` thì run dừng. |
| bất kỳ bước nào có `when` | So thứ bước trên làm ra với `value` (is / is not / contains theo từ / has result…). | Không thỏa → bước bị bỏ qua: không run con, không credit, ghi vào `runs.pipeline.skipped`, giao diện hiện "Skipped — condition not met". |
| approval | Tạm dừng — xem 3.4. | `approved` / `rejected` / `expired`. |

5. Sau mỗi bước: checkpoint, cộng credit và chi phí vào state, phát `pipeline_progress` (chỉ số bước và trạng thái).
6. Hết bước → `_finish_run`: kết quả = kết quả của bước agent/parallel cuối cùng đã chạy; run cha `credits_used = 0`, tổng nằm trong `runs.pipeline`.

### 3.4 Bước chờ duyệt

| Case | Điều xảy ra |
|---|---|
| Tới bước duyệt, nơi gọi có người (Run, Chat, lịch, webhook…) | Run → `waiting_approval`; tạo yêu cầu duyệt và thông báo trong cùng giao dịch. Worker được trả lại; không tốn credit khi chờ. |
| Approve (trang run, chat, `/approvals`, link trong thông báo) | Task resume nhận run (`waiting → running` nguyên tử), graph đi tiếp từ checkpoint. |
| Reject, có "If rejected → làm lại bước N" | Người duyệt ghi được ghi chú (≤ 1000 ký tự). Bước N làm lại, được đưa câu trả lời trước của nó và ghi chú; rồi hỏi lại (yêu cầu duyệt mới). Tối đa 5 vòng; từ chối lần thứ 5 thì run dừng. |
| Reject, không có đường quay lại | Run kết thúc `error`: "Step N was not approved (rejected)". |
| Hết hạn không ai trả lời (60 giây – 24 giờ, mặc định 1 giờ) | Nửa thời gian: một thông báo nhắc. Hết hạn: run kết thúc `error`. **Không** đi theo đường từ chối — tránh việc tự làm lại và hỏi lại vô hạn khi không ai trông. |
| Bấm duyệt hai lần, hoặc hai task resume cùng lúc | Chỉ một cái nhận được run; cái kia rời đi. |
| Agent có bước duyệt được gọi ở nơi không ai duyệt được (agent khác gọi, MCP, A2A) | Bị từ chối ngay từ đầu hoặc kết thúc với thông báo rõ; không treo. |
| Run đang chờ duyệt | Không tính vào giới hạn chạy đồng thời của tài khoản. Mỗi agent tối đa 10 run chờ cùng lúc; run thứ 11 kết thúc với `TOO_MANY_WAITING`. |
| Agent có bước duyệt trong Eval | API từ chối chạy eval (400 `EVAL_HAS_APPROVAL_STEP`). |

### 3.5 Sự cố

| Case | Điều xảy ra |
|---|---|
| Worker chết giữa một bước | Run vẫn `running`, lease tự hết hạn sau 90 giây. Sweeper (mỗi phút) thấy run không có executor và giao lại. Graph tiếp tục từ checkpoint: bước đã xong **không** chạy lại. |
| Run con đang chạy dở lúc worker chết | Được hoàn credit, đánh dấu `timeout`, bước đó chạy lại bằng run con mới (tối đa 3 lần thử). |
| Run con đã xong nhưng checkpoint chưa kịp ghi | Bước chạy lại, tìm thấy run con đã xong theo id cố định và dùng lại — không gọi model lần hai, không trừ tiền lần hai. |
| Celery giao trùng task | Task thứ hai không lấy được lease, rời đi. |
| Mất kết nối DB hoặc Redis giữa chừng | Run giữ `running`; task thử lại hoặc sweeper giao lại. Không đánh dấu lỗi. |
| Task mất khi run còn `pending` | Sau 5 phút sweeper giao lại. |
| Giao lại 5 lần vẫn không xong | Run kết thúc `error`, có ghi lý do. |
| Một bước cứ bị quay lại (duyệt bị từ chối nhiều lần) | Bước đó chạy tối đa 5 lần; lần thứ 6 run dừng với lỗi nêu tên bước. |
| Vòng lặp dài qua nhiều bước | Cắt ở 50 lượt bước. |
| Chạy quá lâu | Cắt khi tổng thời gian chạy các bước vượt 35 phút (thời gian chờ duyệt không tính). |
| Agent trong bước bị xóa sau khi lưu | Bước đó lỗi "agent has been deleted"; theo `on_error`. |
| Hết credit giữa chừng | Run con của bước đó lỗi vì không giữ được credit; các bước trước đã trả tiền, run dừng theo `on_error`. |

### 3.6 Các lối vào

| Lối vào | Khác biệt |
|---|---|
| Tab Run | Trang run hiện khối Steps: từng bước, trạng thái, các run con và kết quả tóm tắt. |
| Chat | Mỗi tin nhắn là một run mới của các bước (không mang lịch sử). Bong bóng trả lời hiện tiến độ từng bước; thẻ duyệt hiện tại chỗ; xong thì kèm tổng chi phí. |
| Lịch, Webhook, Batch | Như agent thường. Webhook callback có thêm `steps` (bước hiện tại, tổng bước, credit, chi phí). |
| Widget công khai | Khách chỉ thấy số bước và trạng thái. Bước duyệt: chủ agent nhận thông báo, khách chờ. |
| MCP, A2A, agent khác gọi (collaborator) | Được, trừ khi agent có bước duyệt. Run con của các bước không tính vào giới hạn 3 run con của delegation. |
| Eval | Mỗi case là một run nhiều bước; chấm câu trả lời cuối. Xem 3.8. |

### 3.7 Mang agent đi nơi khác

| Case | Điều xảy ra |
|---|---|
| Export | File gồm tên, mô tả, các bước, và `step_agents` (prompt, model, tool… của từng agent trong bước) dưới khóa `agent_1…`. |
| Export khi một bước trỏ tới agent đã mất | 409 `STEP_AGENT_UNAVAILABLE`. |
| Import | Tạo các agent trong bước, rồi agent nhiều bước trỏ tới chúng — một giao dịch. Luôn là agent cá nhân, riêng tư. |
| Import file thiếu agent, hoặc agent trong file dùng tool không tồn tại | Từ chối, không tạo gì. |
| Bật công khai | Hiện trong Marketplace với "N steps". |
| Clone | Người clone nhận bản sao riêng tư của từng agent trong bước và một agent "(Clone)" trỏ tới các bản sao đó. |
| Clone khi agent gốc có bước hỏng | 409 `CLONE_UNAVAILABLE`, không tạo gì. |
| Khôi phục phiên bản cũ có bước trỏ tới agent đã xóa | 400 `INVALID_STEP_AGENT`; agent giữ nguyên. |
| Khôi phục phiên bản lưu trước khi có lưu bước | Khôi phục tên, mô tả…; các bước giữ nguyên. |

### 3.8 Eval

| Case | Điều xảy ra |
|---|---|
| Tạo suite | Loại kiểm tra: contains, not contains, equals, regex, LLM judge. Không có case Deep Research, không có kiểm tra nguồn / faithfulness (400 `EVAL_CASE_NOT_FOR_MULTI_STEP`). |
| Ước tính | Tổng giá model của từng bước agent và từng nhánh song song, nhân số case. Bước nào dùng key riêng (BYOK) thì tính 0. |
| Chạy | Mỗi case: một run cha + run con của từng bước, trả tiền như run thường. Không thông báo, không tính vào thống kê agent. |
| Case mà run lỗi | Case ghi `error`, tính là trượt; chi phí các bước đã chạy vẫn tính. |
| Lỗi khi chấm điểm | Ghi vào case; run của case giữ nguyên trạng thái thật của nó. |

### 3.9 Phía client

| Màn hình | Cách cập nhật | Ghi chú tối ưu |
|---|---|---|
| Trang run | Tải lại mỗi 2 giây khi `pending`/`running`; dừng khi chờ duyệt hoặc kết thúc; WebSocket báo `done`/`paused` để tải lại ngay. | Khối bước tính mỗi bước một lần cho mỗi lần dữ liệu đổi. Kết quả run con chỉ gửi 600 ký tự đầu. |
| Chat | Sự kiện `pipeline_progress` qua WebSocket dựng danh sách bước trong bong bóng đang trả lời. | Chỉ tính lại khi có sự kiện mới. |
| Tab Steps | Form cục bộ; chỉ gửi khi bấm lưu. | Giữ nội dung chưa lưu khi đổi tab; dựng lại khi `version` đổi. |
| Điều hướng trang agent | 5 nhóm, 3 nhóm đóng mặc định; nhớ trong `localStorage`. | Nhóm chứa tab đang xem luôn mở. |
| Thông báo | Run con của bước không bật pop-up (vẫn nằm trong chuông). | |
