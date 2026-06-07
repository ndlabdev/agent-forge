# Advanced Workflow Builder — Design & Plan (#5)

> Created: 2026-06-07
> Trạng thái: **IMPLEMENTED (L1–L2)** — parallel execution + frontend editor. 85 test + DB smoke pass.
> Visual drag-drop DAG editor: deferred to L3 (xem cuối).

## Hiện trạng (đã map từ code)
- Workflow = **mảng tuyến tính** các step `{step_number, step_type: agent|condition, agent_id, task_template, on_error, condition}`.
- Thực thi **tuần tự + pointer/branch** trong **một** Celery task (`_execute_workflow_body`); child run chạy **inline** qua `_execute_inner`.
- **Loop đã khả thi**: condition `then_step` trỏ về step trước → vòng lặp, chặn bởi `MAX_EXECUTIONS=50`.
- Templating `{{input}}`, `{{step_N.result}}`; 7 toán tử điều kiện; cap 20 step.
- Trần thời gian: Celery soft-limit 600s cho cả workflow (tuần tự 20×120s = 2400s là rủi ro lý thuyết).

## Khoảng trống thật sự
1. **Parallel execution** — chạy nhiều agent đồng thời (chưa có).
2. **Visual drag-drop editor** — hiện form tuyến tính.
3. Loop nodes tường minh — back-jump đã đủ (thấp ưu tiên).

---

## L1 — Parallel execution (backend)  ⬅️ làm trước

Thêm `step_type="parallel"` với danh sách `branches[]`, mỗi branch `{agent_id, task_template}`, chạy **đồng thời** qua `asyncio.gather` ngay trong workflow task (LLM là I/O-bound → song song thật, **giảm** wall-clock → an toàn hơn với trần 600s).

**Schema (additive):**
```python
class ParallelBranch: agent_id, task_template
WorkflowStepDef.step_type: "agent" | "condition" | "parallel"
WorkflowStepDef.branches: list[ParallelBranch] | None   # parallel only
MAX_PARALLEL_BRANCHES = 5
```
**Execution:** tạo N child run → `asyncio.gather(*[_execute_inner(cid)...], return_exceptions=True)` → gộp kết quả `step_results[step_num]` (gắn nhãn branch) → rollup credit/cost → `on_error=stop` nếu có branch fail → `pointer += 1`.

**An toàn:**
- Cap 5 branch/step; API preflight `active + Σ agent_ids > limit` (đã có) tự chặn vượt concurrent-limit.
- Mỗi child tự reserve/deduct/refund credit (2-pha) — fail → refund, parent rollup chỉ cộng child thật chạy.
- `asyncio.gather` trong cùng loop; mỗi `_execute_inner` mở session riêng (NullPool) — bounded bởi 5.
- Parallel **giảm** wall-clock (5×120s đồng thời ≈ 120s) → tốt cho trần 600s.

## L2 — Frontend parallel
- Form.vue: thêm loại step "parallel" + editor branch (thêm/xoá agent+task, cap 5).
- StepList.vue: viz parallel (badge fan-out).
- types/validation (valibot) đồng bộ backend.

## L3 — Defer (ghi rõ)
- **Visual drag-drop DAG editor**: cần thư viện graph (Vue Flow) + **redesign data model** từ mảng tuyến tính sang graph (node toạ độ + edge tự do). Là dự án lớn riêng, rủi ro cao → tách sau.
- **Explicit loop nodes**: back-jump điều kiện đã cung cấp loop (cap MAX_EXECUTIONS); loop tường minh + iteration-var là nice-to-have.

## Definition of Done (sau L2)
Workflow có thể khai báo step **parallel** (≤5 agent chạy đồng thời), kết quả gộp dùng được ở step sau qua `{{step_N.result}}`, có credit rollup + on_error, hiển thị/sửa được trên UI, bounded concurrency/credit/time, test xanh. Visual editor để L3.
