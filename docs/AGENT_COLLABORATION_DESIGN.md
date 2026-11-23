# Agent-to-Agent Collaboration — Design & Plan (#2, P1 "moat")

> 2026-11-23: calls of one turn now run in parallel (fan-out / fan-in), with shared state and a recomputed time budget — see [features/multi-agent.md](features/multi-agent.md).

> Created: 2026-06-07
> Trạng thái: **IMPLEMENTED (L1–L2)** — migration đã chạy, 68 test pass, 4 DB smoke pass.
> L3 (parallel/debate/shared-context) và org-collaboration: deferred (xem §7–8).
> Tiếp cận: một **coordinator agent gọi sub-agent như một tool** (delegation), mỗi lần gọi tạo một **Run con** — tái dùng gần như toàn bộ hạ tầng engine/tool/credit đã có.

---

## 1. Vì sao chọn cách "delegation tool" (không phải orchestrator mới)

Bản đồ code cho thấy 2 thứ then chốt đã tồn tại:
- **Pattern run cha-con của Workflow**: `Run.workflow_run_id` + tạo child run rồi gọi `_execute_inner(child)` **inline** trong cùng Celery task ([tasks.py `_execute_workflow_body`]). A2A sẽ mirror pattern này với `parent_run_id`.
- **Tool system** chuẩn hoá: `Tool.execute()` có timeout + cap output; engine nạp tool theo `agent.tools` và truyền schema cho LLM.

→ Cho coordinator một tool `delegate_to_agent`. Khi LLM gọi tool, tool tạo Run con cho agent đích và chạy inline, trả kết quả về cho coordinator. **Không cần orchestrator riêng** ở L1 ⇒ ít rủi ro, tái dùng credit/approval/budget sẵn có.

---

## 2. Các luồng (flows)

### 2.1 Config flow
User bật collaboration trên coordinator → chọn danh sách sub-agent được phép gọi → validate (ownership, không cycle, không chọn agent bật approval) → lưu `agents.collaboration_config`.

### 2.2 Execution flow (cốt lõi)
```
API tạo root Run (depth=0, parent=null, root=null)
   └─ run_agent_task.delay → _execute_inner(root)
        ├─ reserve credit (root)  [2-pha sẵn có]
        ├─ engine.run(): nạp tools + (nếu enabled) inject `delegate_to_agent`
        │     LLM gọi delegate_to_agent(agent_id, task)
        │        └─ TOOL._run():
        │             1. validate: agent_id ∈ allowlist? thuộc user? depth < MAX? tree < MAX_CHILD?
        │             2. tạo child Run (parent_run_id=root, root_run_id=root, depth=1)
        │             3. _execute_inner(child) INLINE  → child tự reserve/deduct credit, chạy engine riêng
        │             4. trả child.result (cap kích thước) về cho coordinator LLM
        │        ← coordinator nhận kết quả, tiếp tục suy luận
        └─ finalize credit (root) [confirm/refund]
```

### 2.3 Streaming flow
Tool emit `child_run_start` / `child_run_done` lên kênh Redis `run:{root_id}` (đã có hạ tầng pub/sub) → UI hiện cây chạy live trong LiveStream.

### 2.4 Visualization flow
`GET /runs/{id}/tree` → query `WHERE root_run_id = :id OR id = :id` (nhờ cột `root_run_id` → O(1), không cần recursive CTE) → dựng cây cha-con.

### 2.5 Failure flow
Child fail → tool trả **chuỗi lỗi** về coordinator (coordinator tự quyết định xử lý), **parent KHÔNG tự fail**. Credit của child fail được refund bởi `_execute_inner` (logic sẵn có). Idempotency guard (CRIT-REL-2) áp dụng cho child.

---

## 3. Thay đổi Database

### 3.1 Bảng `runs` — thêm 3 cột
| Cột | Kiểu | Ghi chú |
|---|---|---|
| `parent_run_id` | String FK→runs.id, `ON DELETE SET NULL`, nullable | run cha trực tiếp |
| `root_run_id` | String FK→runs.id, `ON DELETE SET NULL`, nullable | run gốc của cây — cho query cây O(1) & đếm descendant rẻ |
| `depth` | SmallInteger, default 0, server_default '0' | độ sâu delegation |

**Quy ước:** root run có `parent=null, root=null, depth=0`. Child: `parent=<caller>, root=<caller.root or caller.id>, depth=caller.depth+1`.

### 3.2 Index (bảng `runs`)
```python
Index("idx_runs_parent", "parent_run_id", postgresql_where="parent_run_id IS NOT NULL")
Index("idx_runs_root", "root_run_id", "created_at", postgresql_where="root_run_id IS NOT NULL")
```
- `idx_runs_parent`: lấy con trực tiếp + đếm số con để chặn cycle.
- `idx_runs_root`: lấy toàn cây (visualization) + đếm tree-wide để enforce `MAX_CHILD_RUNS`. Partial index ⇒ **không phình** cho run thường (đa số `root_run_id IS NULL`).

> **Tối ưu:** dùng `root_run_id` thay vì recursive CTE — đếm descendant `SELECT count(*) WHERE root_run_id=:root` là index-only, nhanh, không khoá nặng.

### 3.3 Bảng `agents` — thêm 1 cột (mirror `approval_config`)
| Cột | Kiểu | Nội dung |
|---|---|---|
| `collaboration_config` | JSONB nullable | `{enabled: bool, allowed_agent_ids: [str], pattern: "sequential"}` |

### 3.4 Migration
Alembic: add 3 cột `runs` + 2 index + 1 cột `agents`. Backfill: cột mới nullable/default ⇒ **không cần backfill dữ liệu cũ** (depth server_default '0'). An toàn, zero-downtime.

---

## 4. Hằng số an toàn (chống đệ quy / nổ chi phí / quá thời gian)

```python
MAX_DELEGATION_DEPTH = 2     # coordinator → sub → sub-sub là tối đa
MAX_CHILD_RUNS       = 5     # tree-wide: tổng số run con trên toàn cây
CHILD_RUN_TIMEOUT    = 90    # giây/child (so với TOOL_TIMEOUT_SECONDS=30 mặc định)
```

**Vì sao các con số này:** Celery `task_soft_time_limit=600s`. Run con chạy **inline** trong task của root. Worst case `MAX_CHILD_RUNS × CHILD_RUN_TIMEOUT = 5 × 90 = 450s` + overhead root ⇒ **< 600s**, có biên an toàn. Đây là lý do L1 giữ caps thấp; L3 (chạy song song qua task riêng) mới nới được trần này.

**Chi phí:** mỗi run tính credit độc lập (đúng & truy vết được). Tree-wide cap 5 ⇒ tổng chi phí ≤ `(1 + 5) × max_budget`. Có giới hạn cứng.

---

## 5. Bảo mật (không thể thiếu)

| Mối nguy | Biện pháp |
|---|---|
| **Gọi agent tuỳ ý** (LLM bịa agent_id) | Tool chỉ chấp nhận `agent_id ∈ collaboration_config.allowed_agent_ids` (allowlist), **và** verify `agent.user_id == run.user_id` (hoặc cùng org + được assign). Từ chối nếu không khớp. |
| **Đệ quy vô hạn / cycle A→B→A** | `depth < MAX_DELEGATION_DEPTH` + `MAX_CHILD_RUNS` tree-wide + chặn self-delegation (`agent_id != run.agent_id`). |
| **DoS chi phí** | tree-wide credit từ caps trên + per-run `max_budget` engine sẵn có. |
| **Approval lồng nhau gây treo** | L1: **cấm chọn sub-agent có `approval_config.enabled`** (validate ở config time) → tránh child pause chờ người, treo parent. |
| **Rò secret/credential** | Child dùng `run.user_id` của chính user → cùng vault, **không** cho delegation xuyên user. |
| **Tin tưởng output child** | Kết quả child là dữ liệu của chính user (cùng mức tin cậy), được cap kích thước trước khi đưa lại context coordinator. |

---

## 6. Hiệu suất / tối ưu

- **Inline sequential** (như workflow) ⇒ 0 round-trip Celery thừa, dùng lại worker hiện tại.
- **`root_run_id` index** ⇒ query cây & đếm descendant O(1), không recursive CTE, không khoá nặng.
- **Tool timeout override**: thêm class attr `timeout_seconds` cho `Tool` (default 30) — `delegate_to_agent` đặt 90s; engine `extra_timeout` cộng thêm `MAX_CHILD_RUNS × CHILD_RUN_TIMEOUT` khi collaboration bật (giống cách approval nới timeout).
- **Cap output child** (≤ ~8KB, trả qua `ToolResult` để kiểm soát) tránh phình context coordinator.
- **DB session trong tool**: tool tự mở `AsyncSession` (pattern đã có ở custom/db tools) — không cần đổi chữ ký engine.

---

## 7. Kế hoạch theo cấp độ — BẮT ĐẦU & KẾT THÚC

### 🟢 BẮT ĐẦU — L0: Nền móng (1 PR, không đổi hành vi)
- [ ] Alembic migration: `runs.parent_run_id/root_run_id/depth` + 2 index; `agents.collaboration_config`.
- [ ] Model + Pydantic schema `CollaborationConfig` với **validation** (allowlist không rỗng, ownership, chặn self, chặn sub-agent bật approval).
- [ ] Hằng số an toàn (`MAX_DELEGATION_DEPTH/MAX_CHILD_RUNS/CHILD_RUN_TIMEOUT`).
- [ ] Chưa wiring engine ⇒ ship an toàn, review (DB/index/security).

### L1 — MVP delegation tuần tự (giá trị thực đầu tiên)
- [ ] `Tool` base: thêm `timeout_seconds` override.
- [ ] Tool `delegate_to_agent` (chỉ inject khi `collaboration_config.enabled`); context delegation (parent, root, depth, tier, allowlist).
- [ ] Engine: inject tool + nới `extra_timeout`.
- [ ] Tool `_run`: mở session → validate → tạo child Run → `_execute_inner` inline → trả result.
- [ ] API: `collaboration_config` vào `AgentUpdate/AgentOut`.
- [ ] Frontend: tab config "Collaboration" (bật + chọn sub-agent).
- [ ] Review (security + concurrency + credit).

### L2 — Quan sát & vững chắc
- [ ] Streaming `child_run_start/done` trên kênh root; Timeline hiện run lồng.
- [ ] `GET /runs/{id}/tree` + visualize cây ở frontend.
- [ ] Tree-wide budget guard (cộng dồn cost, dừng khi vượt).
- [ ] Admin xem collaboration runs. Test đầy đủ.

### L3 — Pattern nâng cao
- [ ] Parallel delegation (enqueue child thành task riêng → thoát trần 600s).
- [ ] Debate pattern (nhiều agent phản biện → synthesizer).
- [ ] Truyền shared context chọn lọc giữa các agent.

### 🏁 KẾT THÚC — Definition of Done (sau L2)
Một coordinator có thể gọi **≤5 sub-agent** (depth ≤2), mỗi cái là **Run con truy vết được** (rate/retry/credit riêng), **stream live**, **visualize dạng cây**, bị chặn bởi caps **depth/count/budget/time**, an toàn về **ownership + allowlist + no-cycle + no-nested-approval**, và luôn nằm **dưới trần 600s** của Celery. Test xanh, review 3 chiều (DB/bảo mật/hiệu suất) đạt.

---

## 8. Rủi ro & câu hỏi mở (cần chốt trước L1)
1. **Trần 600s vs caps**: chấp nhận L1 caps thấp (5/2/90s) hay muốn parallel ngay ở L1? (khuyến nghị: caps thấp trước).
2. **Approval trong sub-agent**: L1 cấm hẳn (đơn giản, an toàn) — đồng ý?
3. **Credit hiển thị**: tổng credit của cây hiển thị ở root run (rollup) hay từng child riêng? (khuyến nghị: cả hai — child riêng + rollup ở root như workflow).
4. **`delegate_to_agent` là built-in ẩn** (chỉ hiện khi enabled) — không cho user thêm thủ công vào `tools[]`.
