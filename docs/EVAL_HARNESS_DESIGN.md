# Agent Eval Harness — Design & Plan (moat: reliability)

> Created: 2026-06-07 · Status: DESIGN → implementing L0

## Mục tiêu
"Ship agent yên tâm." Một **Eval Suite** = bộ **golden test cases** cho một agent. Chạy suite → mỗi case được chấm bằng **assertion tất định** (contains/regex/equals…) + **LLM-as-judge** (rubric) → pass/fail + score. So với **baseline** để **phát hiện regression** khi đổi prompt/model.

Khác A/B testing: A/B so 2–5 biến thể **một lần**; Eval là **bộ test lặp lại + tiêu chí đúng/sai + baseline** (CI cho agent).

## Tái dùng từ A/B testing (đã map)
- Pattern celery task chạy inline `engine.run()` per case (không qua credit/concurrent path của API).
- Status lifecycle draft→running→completed/failed; WebSocket per-case events; tier gate (paid).
- Frontend: tab + create modal + results matrix + WS hook.

## Mô hình dữ liệu (3 bảng)
- **EvalSuite**: `id, agent_id, user_id, name, description, cases (JSONB), status, created_at, updated_at`.
  - `cases`: `[{ input: str, assertions: [Assertion] }]`. **Assertion** = `{type, value?, criteria?}`; type ∈ `contains|not_contains|equals|regex|judge|retrieves_source|cites_source`. `judge` dùng `criteria` (rubric text).
- **EvalRun**: `id, suite_id, agent_id, user_id, status, total_cases, passed, failed, avg_score, total_cost, total_credits_used, error_message, baseline_run_id?, started_at, completed_at, created_at`.
- **EvalCaseResult**: `id, eval_run_id, case_index, input, output, passed, score, judge_reasoning?, assertions (JSONB per-assertion detail), status, total_cost, duration_ms, run_id?, created_at`.

Index: suite by (agent_id,user_id,created_at); eval_run by (suite_id,created_at); case_result by (eval_run_id,case_index).

## Chấm điểm
- **Tất định**: contains/not_contains/equals (case-insensitive, trim) / regex (ReDoS-guard như workflow) → pass/fail, score 1.0/0.0.
- **Nguồn tri thức** (agent có KB): `value` là tên tài liệu hoặc đoạn "file › section" (không phân biệt hoa thường).
  - `retrieves_source` — **hit@k**: có passage của tài liệu đó trong các lần truy hồi của run (pre-retrieval + mọi `search_knowledge`, đọc từ trace `retrieval` trong steps).
  - `cites_source` — câu trả lời **trích dẫn** đúng nguồn đó (`runs.sources`).
  - UI eval run hiển thị tổng "Retrieval hit@k x/y" và "Citations x/y".
- **Deep Research case** (`case.research = {depth: quick|standard}`): output là báo cáo; tối đa 10 case research / suite (suite chạy tuần tự trong một task), không có depth deep; ước tính credit tính hệ số research.
  - `faithfulness` (chỉ cho case research; `value` = ngưỡng 0–1, mặc định 0.8): lấy mẫu đều ≤ 12 câu có trích dẫn trong báo cáo, một lệnh gọi judge kiểm tra từng câu với **bằng chứng** của nguồn được trích (ghi chú đã trích lúc nghiên cứu, lưu ở `steps[-1].evidence` — không đọc lại web): supported = 1, partial = 0.5. Tự động hoá đúng việc kiểm tra tay "con số có thật trong nguồn không, đúng thời điểm / mẫu số không".
- **judge**: gọi LLM rẻ (haiku/gpt-mini) với rubric `criteria` + output → structured `{pass: bool, score: 0..1, reasoning}`. Tái dùng provider adapter.
- Case **passed** = mọi assertion pass. Case **score** = trung bình score các assertion.
- Suite: `passed/failed` count, `avg_score`.

## Regression vs baseline
EvalRun có `baseline_run_id`. So sánh theo `case_index`: case **passed ở baseline nhưng fail giờ** = **regression** (highlight đỏ). Ngược lại = "fixed".

## Thực thi (mirror A/B task)
Mỗi case → tạo Run, set task=case.input, `engine.run()` inline (reserve credit per case như A/B), capture output → chạy assertions + judge → lưu EvalCaseResult. Aggregate. Cancel-check định kỳ. WS `case_done`/`done`.

**An toàn:** tier gate (paid); credit per case (2-pha); cancel; regex ReDoS-guard; judge dùng model rẻ + timeout; số case cap (vd ≤50/suite).

## Kế hoạch
- **L0** (đang làm): 3 model + migration + schema + constants + CRUD suite (create/list/get/update/delete). Chưa execution.
- **L1**: celery `run_eval` (execute + assertions + judge) + start/cancel/results + WS. Tests.
- **L2**: regression vs baseline + frontend Eval tab (create suite/cases, run, results matrix pass/fail + judge score + regression). Review + commit + merge.
- **L3 (defer)**: import golden case từ rated runs; scheduled eval (CI gate); auto prompt-optimization (eval + search).

## DoD (sau L2)
Tạo được suite golden cases, chạy eval → pass/fail + judge score mỗi case, so baseline phát hiện regression, xem/sửa trên UI; bounded credit/concurrency/time; test xanh.
