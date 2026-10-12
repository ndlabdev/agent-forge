# Áp dụng LangSmith, LangGraph, LangChain — Phân tích & Plan

> Created: 2026-10-11
> Trạng thái: **ĐANG LÀM** trên nhánh `feat/langchain-stack` — P0–P3 xong (2026-10-11), đã chạy E2E trong trình duyệt trên tài khoản chính: xem [`features/langchain-stack-test-cases.md`](features/langchain-stack-test-cases.md). Quyết định đã chốt ở mục 9.
> Thay thế quyết định 2026-10-01 (không dùng LangChain/LangGraph) trong phạm vi nêu dưới đây.

## 1. Tóm tắt

| Phase | Công cụ | Việc | Ước lượng | Phụ thuộc |
|---|---|---|---|---|
| P0 ✅ | — | Test đặc tả cho workflow executor hiện tại | xong | — |
| P1 ✅ | LangSmith | Preset đích nhận trace + thuộc tính `langsmith.*` | xong, E2E đạt | Tài khoản LangSmith free |
| P2a ✅ | LangGraph | Feature flag, chặn env LangSmith SDK; executor workflow mới: checkpoint, resume, không trừ credit hai lần | xong, mặc định vẫn `legacy` | P0 |
| P2b ✅ | LangGraph | Step `approval` (người duyệt giữa workflow) + trace gom theo workflow | xong, E2E đạt | P2a, P1 |
| P3 ✅ | LangChain | KB nhận DOCX và HTML | xong, E2E đạt | — (độc lập) |

Ước lượng là của tôi, cho một người làm, chưa tính thời gian chờ quota LLM cho E2E thật.

**Không đổi:** vòng lặp agent (`core/engine.py`), ba provider adapter, `llm_router`, retrieval (`core/kb.py`), `chunking.py` cho markdown/CSV, structured output. Node của LangGraph gọi `_execute_inner`, không gọi chat model của LangChain — billing, BYOK, prompt caching giữ nguyên, không thêm lời gọi LLM nào.

## 2. Những gì đã kiểm chứng

Chạy thật trong venv tạm (`langgraph==1.2.14`, Python 3.13, `InMemorySaver`):

| Câu hỏi | Kết quả |
|---|---|
| Mảng `steps` với nhảy con trỏ (`then_step`/`else_step`, nhảy lùi = vòng lặp) biên dịch được thành graph? | Được: mỗi step một node, node trả `Command(update=..., goto=...)` |
| Node lỗi giữa chừng, gọi lại `ainvoke(None, config)` | Chạy tiếp từ node lỗi; node trước **không** chạy lại |
| Hai nhánh song song, một nhánh lỗi | Kết quả nhánh thành công được giữ; resume chỉ chạy lại nhánh lỗi |
| `interrupt()` + `Command(resume=...)` | Hoạt động; node chứa `interrupt` **chạy lại từ đầu** khi resume |
| Hủy coroutine giữa node (giống `run_async` khi quá giờ) | Checkpoint còn nguyên, resume được |
| `recursion_limit` | Tính **theo từng lần invoke**, reset khi resume → không thay được `MAX_EXECUTIONS` |
| Serializer (msgpack) với tiếng Việt, float, key kiểu int | Round-trip đúng |
| Xung đột phiên bản với `requirements.txt` | `pip install --dry-run` giải được; thêm 28 package (xem 8.1) |

**Chưa kiểm chứng** (là việc đầu tiên của phase tương ứng):

- `AsyncPostgresSaver` chạy trên event loop dùng chung của worker (`workers/loop.py`) và sau PgBouncer.
- Thời điểm Celery giao lại task khi worker bị kill (mặc định của Redis broker là sau 1 giờ) — chưa tái hiện. Phần còn lại của B1 và B2 đã tái hiện bằng test (mục 4).

## 3. Hiện trạng workflow executor — các vấn đề tìm thấy

Nguồn: `_execute_workflow_body` ([tasks.py:1582](../backend/app/workers/tasks.py)), [workflow_run.py](../backend/app/models/workflow_run.py), [celery_app.py](../backend/app/workers/celery_app.py).

| # | Vấn đề | Bằng chứng | LangGraph giải quyết? |
|---|---|---|---|
| B1 | Task được giao lại → workflow chạy lại từ step đầu, tạo child run mới, trừ credit lần nữa | `step_results` là dict trong bộ nhớ; guard idempotency chỉ bỏ qua khi status đã TERMINAL; `task_acks_late=True` | Có (checkpoint + child run id tất định) |
| B2 | `WorkflowRun` có thể kẹt `running` vĩnh viễn | `reap_stuck_runs` chỉ quét bảng `runs`; khi `run_async` hết giờ nó hủy coroutine bằng `CancelledError`, không lọt vào `except Exception` của `_execute_workflow_inner` | Một phần — cần thêm sweeper (P2a) |
| B3 | Tool cần duyệt trong một step giữ worker suốt thời gian chờ | Step gọi `_execute_inner` không có `allow_suspend`; engine chờ inline | Không trong P2a/P2b; xem P2c |
| B4 | Không có điểm dừng chờ người duyệt ở cấp workflow | `step_type` chỉ có `agent \| condition \| parallel`; `workflow_runs.status` không có `waiting_approval` | Có (P2b) |
| B5 | Live stream của workflow tắt sau 10 phút | `asyncio.timeout(600)` trong `workflow_run_ws`, trong khi ngân sách workflow là 35 phút | Không — sửa riêng trong P2b |
| B6 | Đường thực thi workflow không có test tự động | `test_workflow_parallel.py` chỉ test schema; header ghi "covered by real-DB smoke tests" | Không — đây là lý do có P0 |

B6 là rủi ro lớn nhất của việc viết lại: không có lưới an toàn. P0 tồn tại để tạo ra nó.

Ghi chú trung thực: riêng B1 có thể vá bằng một cột JSONB `step_results` trên `workflow_runs` (vài chục dòng). LangGraph đáng dùng khi lấy cả gói: resume, step chờ duyệt có vòng lặp "sửa lại", nền cho DAG editor (L3 trong `ADVANCED_WORKFLOW_DESIGN.md`).

## 4. P0 — Test đặc tả (xong)

`backend/tests/test_workflow_exec_pg.py`: 18 ca trên Postgres thật. Executor chạy thật; chỉ `_execute_inner` được thay bằng bản giả kết thúc child run theo kịch bản, và event được ghi lại thay vì publish. Chạy:

```
TEST_PG_URL=postgresql+asyncpg://user:pass@localhost:5432/agentforge_test python -m pytest tests/test_workflow_exec_pg.py
```

Mọi ca nhận fixture `wf` tham số hóa theo `ENGINES` (hiện `["legacy"]`). P2a thêm `"langgraph"` vào danh sách đó: cả bộ phải xanh trên executor mới.

Hành vi đã ghi lại, executor mới phải giữ:

- Rẽ nhánh là **nhảy**: sau `then_step`, các step phía sau nó vẫn chạy tiếp theo thứ tự mảng.
- Condition cũng tính vào `MAX_EXECUTIONS`: vòng lặp vô hạn 2 step dừng sau 25 lần chạy agent.
- Step cuối lỗi với `on_error=skip` → workflow `success`, `result` rỗng.
- Nhánh parallel lỗi với `skip` → chuỗi `(failed: …)` được chuyển cho step sau.
- Input chứa `{{step_1.result}}` không được resolve.

Hai lỗi đã tái hiện:

- **B2:** hủy task giữa step 2 → workflow run vẫn `running` (`test_cancelled_workflow_is_left_running_for_redelivery`).
- **B1:** chạy lại workflow đó → step 1 chạy lần hai (`test_redelivered_workflow_does_not_repeat_finished_steps`, đang `xfail(strict)` cho `legacy`; phải xanh với `langgraph`).

Hai việc ban đầu xếp ở P0 được chuyển sang đầu P2a, vì chúng chỉ có nghĩa khi `langgraph` đã được cài:

1. **Feature flag** `WORKFLOW_ENGINE = legacy | langgraph` trong `config.py` (mặc định `legacy`), và cột `workflow_runs.engine` ghi engine của từng run. Task được giao lại luôn dùng engine đã ghi, nên đổi flag không ảnh hưởng run đang chạy.
2. **Chặn LangSmith SDK tự gửi trace.** `langgraph` kéo theo `langchain-core` → `langsmith`. Nếu worker có `LANGSMITH_TRACING=true` và `LANGSMITH_API_KEY`, LangGraph tự gửi toàn bộ state của workflow (kết quả các step = nội dung của người dùng) về tài khoản của nền tảng, bỏ qua `include_content` và guardrail. Ép `LANGSMITH_TRACING=false` trong code khi nạp module graph (trừ khi một setting dev cho phép), thêm test khẳng định.

## 5. P1 — LangSmith làm đích nhận trace

### Bước 0: kết quả (2026-10-11)

LangSmith (vùng US) **nhận OTLP/HTTP JSON**: một trace gửi bằng `tracing.encode` + `tracing.send` tới `https://api.smith.langchain.com/otel/v1/traces` hiện trong project sau khoảng 20 giây, đọc lại qua API thấy 4 run đúng cây: `chain` (agent) → `llm`, `tool`, `llm`; token, model, provider, input/output và `thread_id` đều đúng. Không cần đường protobuf. LangSmith tự đưa các thuộc tính `agentforge.*` vào metadata dưới tên `otel.span.agentforge.*`.

### Bước 0 (kế hoạch ban đầu)

Tạo tài khoản free, thêm đích "Other (OTLP/HTTP)" trỏ `https://api.smith.langchain.com/otel` với header `x-api-key`, bấm "Send test trace".

- Thấy trace trong LangSmith → làm tiếp như dưới.
- Không thấy → LangSmith cần protobuf. Thêm `opentelemetry-proto`, mã hóa payload sang protobuf (đổi id hex → bytes), thêm cột `trace_exports.encoding`. Cộng khoảng 1 ngày.

Lưu ý từ tài liệu LangSmith: endpoint trả `200` **trước khi** xử lý, nên "Trace accepted" của nút Test không chứng minh trace đã vào. Phải nhìn trong LangSmith.

### Thay đổi

**Backend** — [tracing.py](../backend/app/core/tracing.py), theo đúng cách đang làm với `langfuse.observation.*`:

| Thuộc tính thêm | Span | Lý do |
|---|---|---|
| `langsmith.span.kind` = `chain` / `llm` / `tool` | root / chat / tool | LangSmith không suy ra loại run từ `invoke_agent` |
| `gen_ai.system` | root, chat | LangSmith đọc provider từ tên cũ này, không phải `gen_ai.provider.name` |
| `gen_ai.usage.total_tokens` | root, chat | Hiển thị token |
| `langsmith.metadata.{run_id,status,cost_usd,credits_used,agent_id,thread_id}` | root | Lọc và nhóm theo hội thoại |

**Frontend** — [observability.vue](../frontend/app/pages/settings/observability.vue):

- `PresetId` thêm `langsmith-us`, `langsmith-eu` (`https://eu.api.smith.langchain.com/otel`).
- Form: API key (bắt buộc) + tên project (tùy chọn) → header `x-api-key`, `Langsmith-Project`. Cả hai tên hợp lệ với `_HEADER_NAME` hiện tại.
- Sửa `builtHeaders`, `canSave`, text trống ("Add Langfuse, Grafana…"), và dòng trợ giúp nói rõ phải kiểm tra trong LangSmith.

**Test:** mở rộng `test_tracing.py` (thuộc tính mới; không lộ nội dung khi `include_content=False`). E2E trên tài khoản chính, thao tác trong trình duyệt: thêm đích → test → gửi một tin nhắn chat → thấy trace có span LLM và tool.

**Chi phí:** 0 đồng với gói free (5.000 trace/tháng). Không trỏ `OTEL_EXPORTER_OTLP_ENDPOINT` cấp nền tảng vào LangSmith.

## 6. P2 — LangGraph cho workflow

### 6.1 Kiến trúc

```
run_workflow (Celery, queue agent_runs)
  └─ workflow_runner.execute(workflow_run_id)
       1. claim: khóa Redis lock:workflow_run:{id} (có gia hạn) — một executor cho một thread
       2. graph = workflow_graph.compile(workflow.steps)          # thuần, không I/O
       3. graph.ainvoke(input | None | Command(resume=…),
                        {"configurable": {"thread_id": workflow_run_id}}, durability="sync")
       4. kết quả: END → finalize │ __interrupt__ → pause │ exception → để task retry/sweeper resume
```

File mới (không nhồi thêm vào `tasks.py` 4.300 dòng):

| File | Nội dung |
|---|---|
| `app/core/workflow_graph.py` | `compile(steps, deps)` → `StateGraph`. `deps` chứa `run_child`, `publish`, `now` được tiêm vào → test không cần DB |
| `app/core/checkpointer.py` | Pool `psycopg` + `AsyncPostgresSaver`, tạo lười trên loop của worker; `setup()`; dọn thread cũ |
| `app/workers/workflow_runner.py` | claim, invoke, finalize, pause, resume; dùng lại `_execute_inner`, `_publish`, `_resolve_template`, `_evaluate_condition` |

**State:**

```python
class WorkflowState(TypedDict):
    input: str
    results: Annotated[dict[str, str], merge]   # key = str(step_number)
    credits: Annotated[int, add]
    cost: Annotated[float, add]
    executions: Annotated[int, add]             # thay cho biến đếm trong vòng while
    active_ms: Annotated[int, add]              # thời gian chạy thật, không tính lúc chờ duyệt
    last_step: int
    failure: dict | None                        # {"step": n, "message": …}
```

**Ánh xạ step → node:**

| Step | Node làm gì | Đi tiếp |
|---|---|---|
| `agent` | tạo/lấy child run, `_execute_inner`, ghi kết quả | step kế; hoặc END nếu lỗi và `on_error=stop` |
| `condition` | `_evaluate_condition` | `then_step` / `else_step` |
| `parallel` | **một node**, `asyncio.gather` như hiện tại | step kế; hoặc END |
| `approval` (P2b) | `interrupt(...)` | step kế nếu duyệt; `on_reject_step` hoặc END nếu từ chối |

Parallel giữ trong một node thay vì fan-out của LangGraph: ngữ nghĩa và event giống hệt hiện tại, và id tất định (dưới đây) đã đủ để không chạy lại nhánh đã xong.

### 6.2 Ba điểm thiết kế quyết định độ an toàn

**(a) Child run id tất định — chống trừ credit hai lần.** LangGraph chạy lại nguyên node khi resume, nên việc tạo child run phải idempotent:

```
child_id = uuid5(NS, f"{workflow_run_id}:{step}:{state.executions}:{branch}:{attempt}")
```

`state.executions` cố định trong một superstep nên id giống nhau qua các lần chạy lại. Node làm "lấy hoặc tạo":

| Child đã có ở trạng thái | Hành động |
|---|---|
| chưa có | tạo, chạy |
| terminal | dùng lại kết quả, **không** gọi LLM, không trừ credit |
| `pending` | chạy (chưa từng bắt đầu) |
| `running` (mồ côi do worker chết) | `_refund_run_reservation` (đã idempotent), đánh dấu `timeout`, tạo child `attempt+1`; tối đa 3 lần |

Dòng cuối là bắt buộc: `_prepare_new_run` không kiểm tra reservation đã có, chạy lại một run đang `running` sẽ giữ credit lần hai.

**(b) Một executor cho một workflow run.** Khóa Redis có gia hạn định kỳ + chuyển trạng thái nguyên tử (`UPDATE … WHERE status = …`, như `_claim_paused_run`). Thiếu nó, task giao lại trong khi worker cũ còn sống sẽ thành hai executor trên cùng thread, và (a) sẽ coi child đang chạy thật là mồ côi.

**(c) Giới hạn tự đếm.** `MAX_EXECUTIONS` kiểm tra trên `state.executions`, ngân sách thời gian kiểm tra trên `state.active_ms`; `recursion_limit` chỉ là chốt chặn phụ. Lý do: `recursion_limit` reset mỗi lần resume (đã kiểm chứng), và `start_ms` trong bộ nhớ mất khi worker chết.

### 6.3 P2a — ngang bằng tính năng + resume

1. **Spike checkpointer** (nửa ngày, có thể đổi hướng): `AsyncPostgresSaver` trên loop của `workers/loop.py`; qua PgBouncer với `prepare_threshold=None`; đo số kết nối. Nếu vướng → tự viết `BaseCheckpointSaver` trên SQLAlchemy/asyncpg (cộng khoảng 2 ngày).
2. Dependency: `langgraph`, `langgraph-checkpoint-postgres`, `psycopg[binary,pool]` (ghim phiên bản).
3. **DB:**
   - Alembic: `workflow_runs.engine`.
   - Bảng checkpoint (`checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, `checkpoint_migrations`) do `saver.setup()` tạo, gọi trong `entrypoint.sh` sau `alembic upgrade head` (nó tự theo dõi phiên bản; idempotent).
   - `alembic/env.py` hiện không có `include_object` → thêm để autogenerate không đề xuất xóa các bảng này.
   - Pool: `min_size=0`, `max_size=4` mỗi process worker; cập nhật bảng ngân sách kết nối trong `database.py` (worker: 24 → 28).
4. `workflow_graph.py` + `workflow_runner.py` + nhánh theo `engine` trong `run_workflow_task`.
5. **Sweeper** `process_stale_workflow_runs` (beat 60 giây, queue `maintenance`): workflow run `running` mà khóa đã hết hạn → enqueue lại `run_workflow`. Đây là cái sửa B2; an toàn vì resume idempotent.
6. **Dọn checkpoint:** job hằng ngày `adelete_thread` cho workflow run đã terminal quá 7 ngày.
7. **Event:** giữ nguyên tên và payload; thêm `execution` vào `step_start`/`step_done` để frontend bỏ event trùng khi node chạy lại.
8. **Test:** bộ P0 chạy trên engine mới (cổng ngang bằng); thêm: lỗi giữa step → resume không chạy lại step trước; child terminal được dùng lại; child mồ côi được hoàn credit đúng một lần; hai executor đồng thời → một cái thắng; hủy do quá giờ → sweeper resume.

**Xong P2a khi:** bộ test ngang bằng xanh trên cả hai engine; kill worker giữa workflow 3 step trên môi trường dev → chạy tiếp đúng step, số credit bị trừ bằng đúng một lần chạy.

### 6.3.1 Kết quả P2a

- `app/core/workflow_graph.py`, `app/core/checkpointer.py`, `app/workers/workflow_runner.py`; migration `w1f2l3o4w5e6` (`workflow_runs.engine`); hai task beat `resume_stale_workflow_runs` (60 giây) và `prune_workflow_checkpoints` (hằng ngày).
- `test_workflow_exec_pg.py`: 18 ca ngang bằng xanh trên cả `legacy` và `langgraph` (ca "giao lại không chạy lại step đã xong" chỉ xanh trên `langgraph`), cộng 6 ca riêng: step xong trước khi mất kết nối không chạy/trừ lại; run mồ côi được hoàn credit một lần rồi chạy lại; executor thứ hai rời đi; lease được trả; sweeper enqueue lại rồi bỏ cuộc sau 5 lần; dọn checkpoint.
- Spike checkpointer đạt: pool `psycopg` chạy trên loop dùng chung của worker, tạm dừng ở task này và resume ở task khác, 12 workflow đồng thời trên pool 4 kết nối. Lease kiểm tra trên Redis thật.
- Khác plan: bảng checkpoint được tạo khi process dùng lần đầu (không qua `entrypoint.sh`); payload event giữ nguyên, không thêm `execution`.
- **Rà soát lần 2 (2026-10-11)** — sửa 4 lỗi: hai workflow khởi động cùng lúc tạo hai pool checkpoint; guard LangSmith phụ thuộc thứ tự import; sweeper đánh fail workflow khi hàng đợi bị dồn (giờ enqueue lại tối đa 10 phút một lần); executor mất lease vẫn chạy tiếp (giờ tự dừng nếu executor khác đã nhận). Sweeper và job dọn không còn nạp LangGraph hay tạo bảng checkpoint khi engine chưa được dùng.
- **Chạy thật** (Celery worker `-P threads`, Redis và Postgres thật, `_execute_inner` thật với model `loadtest-fake`): workflow 4 step cho kết quả giống hệt trên hai engine. `kill -9` worker giữa step parallel: `legacy` chạy lại từ step 1, người dùng mất 7 credit cho 4 credit công việc; `langgraph` được sweeper resume sau khi lease hết hạn (90 giây), nhánh đã xong được dùng lại, nhánh dở được hoàn credit rồi chạy lại, người dùng mất đúng 4 credit.
- **Chưa làm:** chạy qua PgBouncer thật; LLM thật; build image Docker (lần thử resolve dependency trên Linux/Python 3.12 bị lỗi mạng, chưa có kết luận).

### 6.4 P2b — step `approval`

**Schema** (`schemas/workflow.py`, `validations/workflow.ts`, `types/workflow.ts`):

```python
step_type: Literal["agent", "condition", "parallel", "approval"]
approval: { message_template: str, timeout_seconds: int (60–86400), on_reject_step: int | None }
```

`on_reject_step` trỏ về step trước tạo ra vòng "sửa lại rồi trình duyệt lại". Không được là step cuối; validate tham chiếu như `then_step`.

**DB (Alembic):**

- `workflow_runs.status` thêm `waiting_approval` (sửa `CheckConstraint` và index `idx_workflow_runs_active`).
- `approval_requests`: thêm `workflow_run_id` (FK, nullable); `run_id`, `agent_id` thành nullable; `CHECK` đúng một trong `run_id` / `workflow_run_id`. Dùng lại bảng này để hộp duyệt hiện có hiển thị luôn, thay vì bảng mới. Cần rà các truy vấn giả định `run_id` khác null trong `api/v1/approvals.py`.

**Luồng:**

1. Node gọi `interrupt({step, message})` — không có side effect nào trước đó, vì node chạy lại khi resume.
2. Runner thấy `__interrupt__`: trong **một transaction** tạo `ApprovalRequest` (id tất định → upsert), đặt `waiting_approval`, tạo notification; publish `approval_needed`; task kết thúc, worker được trả.
3. `POST /approvals/{id}/decide`: nếu có `workflow_run_id` → enqueue `resume_workflow_run`.
4. `process_paused_runs` mở rộng: hết hạn approval của workflow; enqueue lại resume bị mất.
5. Resume: claim nguyên tử `waiting_approval → running`, `ainvoke(Command(resume=decision))`.

**Frontend:**

- `workflow/Form.vue`: editor cho step approval.
- `StepList.vue`, `RunTimeline.vue`: hiển thị step và event `approval_needed`.
- Trang run: nút Duyệt / Từ chối, trạng thái "đang chờ duyệt".
- `useWorkflowWebSocket.ts`: khi `waiting_approval` thì đóng kết nối và mở lại khi run chạy tiếp.
- Backend WS: bỏ giới hạn cứng 600 giây (B5) — thay bằng timeout theo trạng thái run.

**Trace gom theo workflow** (làm ở đây vì cần executor mới):

- `trace_id` của step run = id của workflow run; span gốc của step run có `parentSpanId` = span workflow.
- Thêm span gốc `workflow <name>` gửi khi workflow kết thúc **ở mọi trạng thái**. Bắt buộc: LangSmith bỏ span con nếu span cha không bao giờ tới.
- Child run do delegation bên trong một step đang lấy trace id từ `root_run_id`; phải đổi sang lấy theo workflow của root run (thêm một truy vấn trong `export_run`), nếu không cây trace bị tách đôi.
- Hệ quả: workflow 10 step tốn 1 trace thay vì 10.

**Xong P2b khi:** E2E trong trình duyệt trên tài khoản chính: tạo workflow agent → approval → agent; chạy; từ chối → quay lại step 1; duyệt → hoàn tất; trong lúc chờ không có task nào giữ worker; trace hiện một cây duy nhất.

### 6.4.1 Kết quả P2b (2026-10-11)

- **Backend:** step `approval` (`message_template`, `timeout_seconds`, `on_reject_step`); migration `w2a3p4p5r6o7` (`workflow_runs.status` có `waiting_approval`; `approval_requests.workflow_run_id`, `run_id`/`agent_id` thành nullable). Node dùng `interrupt`; runner tạo approval với id tất định trong cùng transaction với việc chuyển sang `waiting_approval`. `POST /approvals/{id}/decide` enqueue lại workflow; `process_paused_runs` cho hết hạn và enqueue lại resume bị mất. Workflow có step approval bị từ chối khởi chạy khi `WORKFLOW_ENGINE=legacy`.
- **Kết quả của step:** `{{step_N.result}}` của step approval là `approved` / `rejected` / `expired`. Bị từ chối hoặc hết hạn mà không có `on_reject_step` → workflow `error` với "Step N was not approved (…)".
- **Trace:** các run của một workflow (kể cả run được delegate bên trong step) dùng chung trace của workflow run, dưới span gốc `workflow <name>` gửi khi workflow kết thúc. Đã xác nhận trên LangSmith: một trace, cây đúng, dù span con được gửi trước span cha.
- **Frontend:** nút "Approval" và editor trong `workflow/Form.vue`; `StepList`, `RunTimeline`; thẻ duyệt trên trang workflow run (`workflow/PendingApproval.vue`); `ApprovalCard` và trang `/approvals/[id]` hiển thị approval của workflow. Lint và typecheck sạch.
- **WebSocket:** giới hạn 600 giây nâng lên 2.700 giây (B5); trang run poll mỗi 5 giây khi đang chờ duyệt.
- **Đã chạy thật** với Celery worker (model giả): tạm dừng → không giữ lease → từ chối → quay lại step 1 và tạm dừng lần hai → duyệt, chỉ sweeper enqueue → hoàn tất; người dùng bị trừ đúng 3 credit cho 3 agent run.
- **Chưa làm:** E2E trong trình duyệt (tạo workflow có step approval, chạy, duyệt trên trang run); với workflow chờ duyệt lâu hơn thời gian LangSmith giữ span con chờ span cha, các step có thể không hiện — chưa đo.

### 6.4.2 Rà soát độ ổn định (2026-10-11)

Sửa sau khi rà soát lại P2a và P2b:

| Vấn đề | Sửa |
|---|---|
| Workflow bị sửa trong lúc run đang chờ duyệt hoặc đang được resume → graph dựng lại từ định nghĩa mới, lệch với checkpoint | `workflow_runs.steps` lưu các step lúc bắt đầu; run luôn chạy theo bản đó |
| Lỗi kết nối tạm thời tới Postgres/Redis (SQLAlchemy, psycopg, redis-py) bị coi là lỗi của workflow → run bị đánh `error` vĩnh viễn | Các lỗi này để run ở `running`; task retry hoặc sweeper chạy tiếp từ checkpoint |
| Task lỗi trước khi lấy được lease → run kẹt `pending` mãi | Sweeper enqueue lại run `pending` quá 5 phút mà không có executor |
| Executor có thể ghi đè trạng thái của run vừa bị kết thúc ở nơi khác | Chuyển trạng thái có điều kiện (`pending`/`waiting_approval` → `running`; không đụng run đã terminal) |
| Sweeper bỏ cuộc nhưng không gửi span gốc của workflow | Có gửi |
| Executor tự dừng khi mất lease để lại log "raised unexpected" | Task kết thúc sạch với một dòng cảnh báo |

Chạy thật với Celery worker (`-P threads`), Redis và Postgres thật, model giả:

- **Tải đồng thời:** 24 workflow (mỗi cái 5 agent run, có step parallel), 16 luồng: 24/24 `success`, 120 agent run, trừ đúng 120 credit, 14 kết nối Postgres, không lỗi trong log.
- **Lease biến mất giữa chừng** (xóa key trong Redis): executor lấy lại lease ở nhịp kế và chạy xong; trừ đúng 5 credit.
- **Lease bị executor khác giữ:** executor tự dừng, run ở `running`; sweeper resume sau khi lease được trả; hai run dở được hoàn credit; trừ đúng 5 credit.
- **Migration:** downgrade về `t1r2u3s4t5l6` rồi upgrade lại chạy được.

Giới hạn đã biết, chưa xử lý:

- Hai executor có thể chạy chồng nhau tối đa khoảng 30 giây (một nhịp heartbeat) nếu lease bị mất **và** bị executor khác lấy ngay. Trong khoảng đó executor mới coi run đang chạy của executor cũ là mồ côi.
- Chưa chạy với LLM thật, PgBouncer, hay image Docker build từ `requirements.txt` mới.

### 6.5 P2c — để sau, chỉ làm khi cần

Cho tool approval **bên trong** một step tạm dừng thay vì giữ worker (B3): child chạy với `allow_suspend=True`, node `interrupt` khi child `waiting_approval`, và child xong thì kích resume workflow. Phức tạp ở step parallel có nhiều child cùng dừng. Chưa đưa vào plan này.

## 7. P3 — LangChain cho KB

**Phạm vi:** thêm DOCX và HTML. PPTX và XLSX để ngoài: loader của LangChain cho hai định dạng này cần `unstructured`, rất nặng.

| Chỗ sửa | Thay đổi |
|---|---|
| `schemas/knowledge_base.py` | Thêm MIME và đuôi `.docx`, `.html`, `.htm` |
| `api/v1/knowledge_bases.py` | Kiểm tra chữ ký file (`PK\x03\x04` cho DOCX), vì trình duyệt hay gửi MIME rỗng/sai cho `.docx` |
| `core/kb_loaders.py` (mới) | Registry `content_type → loader`; `Docx2txtLoader`, `BSHTMLLoader` từ `langchain-community`; trả text + gợi ý kiểu chunk |
| `tasks.py` `_extract_kb_text` | Gọi registry; PDF/text giữ đường cũ |
| `core/chunking.py` | HTML: tách theo heading bằng `HTMLHeaderTextSplitter` (`langchain-text-splitters`) → điền `Chunk.section`; markdown/CSV không đổi |
| `kb/DocumentUpload.vue` | `ALLOWED_TYPES`, `ALLOWED_EXTENSIONS` |
| `docs/features/knowledge-bases.md` | Cập nhật |

**An toàn:** DOCX là file zip → giới hạn kích thước sau giải nén; giữ trần `max_chars=200_000` như PDF; HTML bỏ `script`/`style`; import loader lười bên trong hàm (chỉ worker `default` trả chi phí import).

**Đánh đổi đã biết:** `Docx2txtLoader` trả text phẳng, mất heading. Nếu `test_rag_quality` cho thấy chất lượng truy hồi kém hơn PDF/markdown, thay bằng một `BaseLoader` tự viết trên `python-docx` xuất markdown để đi qua `_chunk_markdown`.

**Test:** fixture DOCX/HTML nhỏ; file giả mạo đuôi; zip bomb; E2E upload trong trình duyệt rồi hỏi agent một câu chỉ tài liệu đó trả lời được.

### 7.1 Kết quả P3 (2026-10-11) — khác plan ở phần dependency

- **Không dùng `langchain-community`:** chính package này báo nó đang bị ngừng bảo trì ("being sunset"). `Docx2txtLoader` của nó cũng chỉ trả text phẳng, mất heading.
- **Thay bằng:** `app/core/kb_loaders.py` gồm hai loader theo interface `BaseLoader` của `langchain-core`:
  - DOCX → Markdown bằng `python-docx` (giữ heading, danh sách, bảng theo đúng thứ tự);
  - HTML → Markdown bằng `HTMLHeaderTextSplitter` của `langchain-text-splitters`, sau khi bỏ script, style, nav, header, footer, form và gỡ thẻ inline.
- Cả hai ra Markdown nên đi qua `_chunk_markdown` sẵn có: chunk biết mục của nó, câu trả lời trích nguồn kèm đường dẫn mục.
- Dependency thêm: `langchain-text-splitters`, `python-docx` (nhẹ; `langchain-core` đã có sẵn do LangGraph).
- An toàn: kiểm tra chữ ký zip khi upload; từ chối zip không phải Word và zip giải nén quá 100 MB; parser không resolve entity; trần 200.000 ký tự.
- `.docx`/`.html`/`.htm`: đuôi file quyết định content type (trình duyệt hay gửi type rỗng cho `.docx`).

## 8. Rủi ro chung

### 8.1 Dependency

28 package mới nếu làm cả ba phase. Đáng chú ý:

- `psycopg` (LGPL-3.0): dùng như thư viện thì không ràng buộc mã nguồn dự án, nhưng nên biết.
- `langchain-community` kéo `langchain-classic`, `numpy`, `aiohttp`, `requests` → image nặng hơn. Chỉ P3 cần; nếu muốn nhẹ, P3 có thể chỉ dùng `langchain-core` + `langchain-text-splitters` và tự viết hai loader.
- Ghim phiên bản chính xác; nâng cấp LangGraph phải chạy lại bộ test ngang bằng vì định dạng checkpoint có thể đổi.

### 8.2 Bảng rủi ro

| Rủi ro | Mức | Giảm thiểu |
|---|---|---|
| Executor mới lệch hành vi so với cũ | Cao | P0 + cổng ngang bằng; flag theo từng run |
| Trừ credit hai lần khi resume | Cao | 6.2 (a), (b); test riêng |
| LangSmith không nhận JSON | Trung bình | Bước 0 của P1; đường protobuf |
| `psycopg` không hợp loop dùng chung / PgBouncer | Trung bình | Spike đầu P2a; phương án tự viết saver |
| Lộ nội dung người dùng qua LangSmith SDK | Trung bình | Mục 4, việc 2 (đầu P2a) |
| Bảng checkpoint phình | Thấp | Job dọn 7 ngày |
| Nâng cấp LangGraph làm hỏng checkpoint đang dở | Thấp | Chỉ nâng khi không có run `waiting_approval` lâu, hoặc để chúng hết hạn trước |

### 8.3 Rollout và rollback

1. P0, P1 merge thẳng (chỉ thêm test / chỉ thêm thuộc tính và preset).
2. P2a: deploy với `WORKFLOW_ENGINE=legacy` → bật `langgraph` cho tài khoản chính → mặc định `langgraph` → sau 2 tuần ổn định mới xóa executor cũ.
3. Rollback: đổi flag về `legacy`. Run đã bắt đầu bằng `langgraph` vẫn chạy bằng `langgraph` (cột `engine`), nên **không** gỡ code mới khi rollback.
4. P2b chỉ bật khi `langgraph` đã là mặc định: step `approval` không chạy được trên executor cũ → API từ chối tạo step này khi flag là `legacy`.

## 9. Quyết định đã chốt (2026-10-11)

1. **Checkpointer:** bản chính thức, `psycopg`.
2. **Phạm vi P2:** cả P2a và P2b.
3. **Phạm vi P3:** DOCX và HTML.
4. **API key LangSmith:** sẽ có sau. Code P1 làm trước; bước 0 của P1 (xác nhận LangSmith nhận OTLP JSON) và E2E chờ key.
