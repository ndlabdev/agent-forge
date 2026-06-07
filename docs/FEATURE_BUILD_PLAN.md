# AgentForge — Kế hoạch triển khai theo cấp độ (Build Plan)

> Created: 2026-06-07
> Phạm vi: các tính năng **chưa hoàn thành** trong `ROADMAP.md` + `docs/FEATURE_PLAN.md`.
> Triết lý: mỗi tính năng chia thành **cấp độ (Level) L0 → L3** để ship tăng dần (MVP trước, nâng cao sau), thay vì làm "một phát ăn ngay".

## Quy ước cấp độ

| Cấp | Ý nghĩa | Tiêu chí ship |
|---|---|---|
| **L0** | Nền móng (schema/migration/contract) | Có model + migration + endpoint stub, không vỡ hệ thống cũ |
| **L1** | MVP dùng được | Luồng chính chạy end-to-end, UI tối thiểu |
| **L2** | Hoàn thiện | Edge case, streaming, RBAC, rate-limit, admin, test |
| **L3** | Nâng cao / khác biệt | Tối ưu, pattern phức tạp, trải nghiệm cao cấp |

Điểm phức tạp: 🟢 dễ · 🟡 vừa · 🔴 khó.

---

## Bảng ưu tiên tổng (thứ tự đề xuất build)

| # | Tính năng | Ưu tiên | Độ khó | Phụ thuộc | Lý do xếp hạng |
|---|---|---|---|---|---|
| 1 | **Multi-modal Input** | P1 | 🟡 | Không | Tận dụng model vision có sẵn, ROI nhanh, mở khoá Chat/Run chất lượng |
| 2 | **Agent-to-Agent Collaboration** | P1 | 🔴 | Run tree, engine | Tác động cao nhất, là "moat" sản phẩm |
| 3 | **Export & Reporting** ✅ | P2 | 🟢 | Analytics có sẵn | **DONE** — CSV export + scheduled email reports |
| 4 | **SSO / SAML** | P2 | 🔴 | Auth, Org | Chốt chặn bán enterprise |
| 5 | **Advanced Workflow Builder** ✅ | P3 | 🔴 | A2A (#2) | **DONE (L1–L2)** — parallel steps; visual editor deferred |
| 6 | **Marketplace Monetization** | P3 | 🔴 | Billing, Stripe Connect | Doanh thu nền tảng, cần pháp lý |
| 7 | **Plugin System** | P3 | 🔴 | Tool registry | Dài hạn, rủi ro bảo mật cao |
| 8 | **Mobile App** | P3 | 🟡 | API ổn định | Làm cuối, sau khi API đóng băng |

---

## 1. Multi-modal Input  (P1 · 🟡) — ✅ **DONE**

**Phát hiện:** image input vốn **đã được triển khai sẵn** (dù roadmap ghi "Not started"). Công việc thực tế là **audit/hardening phần ảnh** + vá 2 gap còn lại (replay ảnh chat, audio). Đã hoàn thành theo 3 phase, 52 backend test pass.

### L0 — Nền móng — ✅ đã có sẵn
- [x] Cờ `supports_vision` trong `ai_model` + routing `select_model(..., has_images=...)` fail-closed.
- [x] Schema attachment chuẩn hoá trong `runs.attachments` / `chat_messages.attachments` JSONB.

### L1 — Ảnh trong Run/Chat — ✅ đã có sẵn
- [x] Engine build content block đa phương thức (Anthropic/OpenAI/Gemini đều convert).
- [x] Frontend drag-drop ảnh + preview thumbnail (`FileDropZone.vue`).
- [x] Giới hạn theo tier (số ảnh, dung lượng) enforce ở upload + re-run + engine.

### Phase 1 — Audit & hardening ảnh — ✅
- [x] Bỏ `image/gif` dead-config (đồng bộ 4 nguồn cấu hình).
- [x] Verify **magic-byte** ảnh chống file giả danh (`storage._verify_image_signature`).

### Phase 2 — Replay ảnh trong lịch sử chat — ✅
- [x] `_build_chat_history` replay ảnh ≤2 lượt gần nhất, cap ≤3 ảnh, lượt cũ → ghi chú text.
- [x] Fix latent bug: ước lượng token block ảnh phẳng (không đếm base64) → không cắt nhầm lịch sử.

### Phase 3 — Audio input (transcription) — ✅
- [x] Service `core/transcription.py` (Whisper → text, timeout, graceful).
- [x] Tier limits audio (free=0, pro=2, business=5; ≤25MB) + `max_bytes` override ở storage.
- [x] Budget tổng thời gian transcription (300s) để không chạm Celery soft-limit.
- [x] Frontend: upload + validate audio trong `FileDropZone.vue`.

### L3 / Follow-up (chưa làm — backlog)
- [ ] Ghi âm trong trình duyệt (hiện chỉ upload).
- [ ] Thumbnail ảnh lượt cũ trong transcript (hiện hiển thị icon).
- [ ] **F-A1**: ảnh >10MB cho gói pro/business (dùng lại `max_bytes`).
- [ ] **F-A2**: magic-byte cho audio. **F-A4**: tính credit cho transcription/token ảnh.
- [ ] OCR/extract bảng vào KB; output đa phương thức.

---

## 2. Agent-to-Agent Collaboration  (P1 · 🔴) — *tính năng "moat"* — ✅ **DONE (L1–L2)**

**Đã triển khai** (chi tiết: `docs/AGENT_COLLABORATION_DESIGN.md`). Migration đã chạy; 68 test + 4 DB smoke pass.
- ✅ L0: run tree (`parent_run_id`/`root_run_id`/`depth` + index), `collaboration_config`, schema + validation, constants.
- ✅ L1: tool `delegate_to_agent` (hidden, roster động), engine wiring, timeout, UI config — chạy **tuần tự** (delegation đồng bộ).
- ✅ L2: streaming child events, `GET /runs/{id}/tree`, viz cây live, budget guard ($10 + count + 570s).
- ✅ Reliability: orphan-child reaper (refund credit + đóng run kẹt).
- ⏳ L3 (defer): parallel/debate/shared-context (cần orchestrator task riêng), org-collaboration, fail-fast option.

**Hiện trạng ban đầu:** Run **chưa có** `parent_run_id` (chỉ có `workflow_run_id`). Engine chạy 1 agent/loop. Cần mở rộng có kiểm soát để tránh đệ quy vô hạn / nổ chi phí.

### L0 — Nền móng (run tree)
- [ ] Migration: thêm `parent_run_id` (FK self, `SET NULL`) + `depth` (SmallInt) vào `runs` + index.
- [ ] Hằng số an toàn: `MAX_DELEGATION_DEPTH = 3`, `MAX_CHILD_RUNS = 10` (giống `MAX_STEPS`/`MAX_TOOL_CALLS` hiện có).
- [ ] Schema cấu hình `collaboration` JSONB trên Agent: `{enabled, allowed_agent_ids[], pattern}`.

### L1 — MVP (delegation tuần tự)
- [ ] **Tool nội bộ `delegate_to_agent`**: coordinator gọi agent con như một tool (tái dùng toàn bộ hạ tầng tool + approval + budget).
- [ ] Mỗi delegation tạo 1 Run con (`parent_run_id`, `depth+1`), trừ credit độc lập, kế thừa kiểm tra concurrent-limit.
- [ ] Chặn vòng lặp: kiểm tra depth + chống tự gọi chính nó.
- [ ] Frontend: cấu hình "agent con được phép gọi" trong tab Configuration.

### L2 — Hoàn thiện
- [ ] Streaming cây run: event `child_run_start/done` trên WebSocket (tái dùng Redis pub/sub).
- [ ] API `GET /runs/{id}/tree` trả cây cha-con.
- [ ] Frontend: visualize cây/đồ thị tương tác agent.
- [ ] Shared context: truyền chọn lọc kết quả giữa các agent (không nhồi toàn bộ → kiểm soát token).

### L3 — Pattern nâng cao
- [ ] Pattern **parallel** (coordinator fan-out nhiều agent song song — tái dùng ý tưởng concurrency slot của workflow).
- [ ] Pattern **debate** (nhiều agent phản biện → tổng hợp).
- [ ] Aggregator/synthesizer step.

**Rủi ro lớn:** nổ chi phí & đệ quy → bắt buộc depth-cap + budget-cap per-tree ở L0/L1. **Đây là phần cần thiết kế kỹ trước khi code.**

---

## 3. Export & Reporting  (P2 · 🟢) — *quick win* — ✅ **DONE (L1–L2)**

**Đã triển khai.** Migration `r1e2p3o4r5t6` đã chạy; 77 test + 2 DB smoke pass.

### L1 — Export CSV — ✅
- [x] `GET /analytics/export?report=summary|cost_by_agent|runs&format=csv` (tái dùng `_parse_date_range`/`_base_filter`).
- [x] **Chống CSV formula-injection** (`utils/csv_export.py`) + cap 10k dòng cho runs.
- [x] Dropdown Export trên trang Analytics (thay CSV client cũ vốn không escape comma).

### L2 — Báo cáo định kỳ — ✅
- [x] `User.email_report_frequency` (off/weekly/monthly) + migration + opt-in UI (`ReportSelector.vue`).
- [x] Celery beat `send_reports` (crontab 09:05 UTC, self-gate weekly Mon / monthly 1st) — tái dùng email digest.
- [x] Cost allocation per-agent (CSV + trong email report).

### L3 / Follow-up (defer)
- [ ] **PDF export** (cần thêm dependency reportlab/weasyprint).
- [ ] Per-org-member allocation, custom dashboard builder.

### L3
- [ ] Custom dashboard builder (kéo-thả widget) — tách backlog riêng.

**Lý do dễ:** không có schema mới phức tạp, dựa hoàn toàn trên data + hạ tầng email đã chạy.

---

## 4. SSO / SAML  (P2 · 🔴) — *chốt bán enterprise*

**Hiện trạng:** Auth đã có OAuth + JWT rotation + Org RBAC → có nền tốt. Cần thêm SAML/OIDC ở cấp org.

### L0 — Nền móng
- [ ] Model `SSOConfig`: `org_id, provider(saml|oidc), metadata_url, entity_id, certificate(encrypted), enabled` + migration. Dùng AES-256-GCM (`utils/crypto.py`) cho certificate/secret.

### L1 — MVP OIDC
- [ ] OIDC generic trước (đơn giản hơn SAML): `GET /auth/sso/{org_slug}` initiate, `POST /auth/sso/callback`.
- [ ] Auto-provision user khi đăng nhập lần đầu (gắn vào org).
- [ ] Nút "Đăng nhập SSO" theo org slug trên trang login.

### L2 — SAML 2.0
- [ ] SAML SP (python3-saml), hỗ trợ Okta/Azure AD.
- [ ] Trang cấu hình SSO trong org settings.
- [ ] Tùy chọn ép buộc SSO-only cho thành viên org.

### L3
- [ ] IP allowlist per-org.
- [ ] SCIM provisioning (đồng bộ user tự động) — backlog.

**Rủi ro:** bảo mật cao (chữ ký, replay) → cần test kỹ + thư viện chuẩn, không tự code crypto SAML.

---

## 5. Advanced Workflow Builder  (P3 · 🔴) — ✅ **DONE (L1–L2; visual editor deferred)**

**Đã triển khai** (chi tiết: `docs/ADVANCED_WORKFLOW_DESIGN.md`). 85 test + smoke DB thật pass.

### L1 — Parallel (backend) — ✅
- [x] `step_type="parallel"` + `branches[]` chạy đồng thời qua `asyncio.gather` (≤5 branch); kết quả gộp `{{step_N.result}}`; credit rollup; on_error.
- [x] Fix bug **identity-map staleness** (parallel luôn fail) → đọc theo column.
- [x] API gom agent_id cả branch (ownership + preflight đếm theo run, sửa bug agent trùng).
- [x] Loop — đã có sẵn qua condition back-jump (cap MAX_EXECUTIONS=50).

### L2 — Frontend parallel — ✅
- [x] Form.vue: nút "Parallel" + editor branch (thêm/xoá 2–5) + preview pill.
- [x] StepList.vue nhãn "N× parallel"; types + valibot variant.

### L3 — Defer (ghi rõ)
- [ ] **Visual drag-drop DAG editor** (cần Vue Flow + redesign data model linear→graph — dự án lớn riêng).
- [ ] Explicit loop nodes (back-jump đã đủ); pause/resume; sub-workflow lồng nhau.

---

## 6. Marketplace Monetization  (P3 · 🔴)

### L0/L1
- [ ] Stripe **Connect** cho creator nhận tiền (KYC, payout).
- [ ] Model: pricing per-agent (credit/usage), revenue-share %.
### L2
- [ ] Ledger doanh thu creator, dashboard thu nhập, đối soát.
### L3
- [ ] Refund/dispute, thuế, chương trình khuyến mãi.

**Rủi ro:** pháp lý + thanh toán xuyên biên giới. Cần làm sau khi billing core ổn định.

---

## 7. Plugin System  (P3 · 🔴)

### L1
- [ ] Định nghĩa plugin manifest + sandbox thực thi (tách biệt, giới hạn quyền — tái dùng SSRF/timeout guard).
### L2
- [ ] Plugin registry + review/duyệt + versioning.
### L3
- [ ] UI widget plugin, marketplace plugin.

**Rủi ro bảo mật cao nhất** (chạy code bên thứ ba) → cân nhắc kỹ mô hình sandbox trước.

---

## 8. Mobile App  (P3 · 🟡)

- [ ] L1: app native (hoặc PWA) chỉ đọc — xem run, nhận notification push.
- [ ] L2: trigger run nhanh, duyệt approval (gắn với Human-in-the-Loop đã có).
- [ ] L3: chat đầy đủ.
- **Điều kiện tiên quyết:** đóng băng (freeze) API v1 + push notification infra.

---

## Lộ trình theo Sprint (đề xuất)

| Sprint | Nội dung | Mục tiêu ship |
|---|---|---|
| **S1** | Multi-modal L0+L1 · Export L1 | Ảnh trong Run + xuất CSV |
| **S2** | A2A L0+L1 · Multi-modal L2 | Delegation tuần tự + ảnh trong Chat |
| **S3** | A2A L2 · Export L2 | Cây run + visualize + email report |
| **S4** | SSO L0+L1 (OIDC) | Đăng nhập OIDC cho org |
| **S5** | SSO L2 (SAML) · A2A L3 | Okta/Azure + pattern parallel/debate |
| **S6+** | Advanced Workflow → Monetization → Plugin → Mobile | Theo nhu cầu thị trường |

## Nguyên tắc xuyên suốt (theo Architecture Notes có sẵn)
- Mọi tính năng: FastAPI router + SQLAlchemy model + Pydantic + TanStack Query + Valibot.
- Model mới ⇒ bắt buộc Alembic migration.
- WebSocket dùng lại `useWebSocketBase.ts` + Redis pub/sub.
- Credit phải đi qua **reservation 2-pha** có sẵn.
- Admin endpoint kèm detail modal theo pattern hiện tại.
</content>
</invoke>
