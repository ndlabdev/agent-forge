# Agents — kế hoạch nâng cấp UI/UX

> 2026-10-25. Rà soát trên code, dữ liệu dev và trình duyệt (tài khoản demo, 94 agent; một agent một bước, một agent nhiều bước; 1440px, 390px, chế độ tối; axe WCAG 2.2 AA trên **mọi tab**).
> Đồng bộ với các màn hình đã làm mới: Runs, Knowledge Bases, Custom Tools, MCP Servers, Prompt Library.

## 1. Các trang liên quan

### 1.1 Trong khu vực Agents

| Trang | Nội dung | File chính |
|---|---|---|
| `/agents` | Danh sách: tìm, lọc model / tool, thẻ agent (Run, Edit, Delete), Import | `pages/agents/index.vue`, `components/agent/Card.vue`, `FilterBar.vue`, `ImportModal.vue` |
| `/agents/new` | Bắt đầu từ Gallery, từ đầu, hoặc agent nhiều bước (công thức) | `pages/agents/new.vue`, `Form.vue`, `StepsForm.vue` |
| `/agents/:id` | Khung trang: tiêu đề, banner cập nhật Gallery, menu bên (5 nhóm, 18 tab), số liệu, Publish / Export / Delete | `pages/agents/[id].vue`, `DetailNav.vue`, `DetailSidebar.vue`, `AccessBanner.vue` |

**Các tab của `/agents/:id`** (trong ngoặc là giai đoạn nâng cấp gần nhất):

| Nhóm | Tab | Component | Đã làm mới |
|---|---|---|---|
| Use | Run | `RunTab.vue` | — |
| | Chat | `chat/ChatPanel.vue` | một phần (đợt Runs: `?session=`, axe) |
| | Batch | `BatchTab.vue`, `batch/*` | B1–B5 |
| Build | Steps (agent nhiều bước) | `StepsForm.vue`, `steps/*` | S1–S6 |
| | Configuration | `Form.vue`, `PromptLink.vue`, `ToolPicker.vue`, `OutputSchemaConfig.vue`, `GuardrailsConfig.vue`, `ApprovalConfig.vue`, `CollaborationConfig.vue` | PL2 (Instructions) |
| | Knowledge | `KnowledgeTab.vue` | KB2 |
| | Versions | `VersionHistory.vue` | — |
| Improve | Examples | `ExamplesTab.vue` | — |
| | Memory | `MemoriesList.vue`, `MemoryPeople.vue` | M0–M4 |
| | Evals | `EvalTab.vue`, `eval/*` | E0–E5 |
| | Optimize | `OptimizeTab.vue`, `optimize/*` | đợt Auto-Optimize |
| Automate & share | Schedules | `ScheduleList.vue`, `ScheduleModal.vue` | SC0–SC4 |
| | Webhooks | `WebhookSettings.vue`, `webhook/*` | W0–W4 |
| | Widget | `WidgetTab.vue`, `widget/*` | G0–G3 |
| | Connect | `ConnectTab.vue` | — |
| | Team | `TeamTab.vue` | O2 |
| Monitor | Monitoring | `MonitoringTab.vue` | — |
| | Alerts | `NotificationSettings.vue` | — |

### 1.2 Nơi khác chạm tới agent

| Nơi | Liên quan |
|---|---|
| Dashboard | thẻ số liệu, Recent runs |
| Runs (`/runs?agent=`) | lọc theo agent; trang run dẫn về agent |
| Gallery | cài agent mẫu (tạo agent), Publish từ agent, banner "phiên bản mới" |
| Prompt Library | agent dùng prompt của thư viện (Instructions) |
| Knowledge Bases / Custom Tools / MCP Servers | "Use in an agent", ToolPicker, xoá kèm gỡ khỏi agent |
| Approvals (`/approvals`) | phê duyệt tool của agent |
| Admin `/admin/agents` | quản trị |
| Developers | ví dụ API `/agents` |
| `docs/features/agents.md` | tài liệu tính năng |

## 2. Hiện trạng đã kiểm

### 2.1 Lỗi và chỗ thiếu (có bằng chứng)

| # | Màn hình | Vấn đề | Bằng chứng | Mức |
|---|---|---|---|---|
| A1 | Danh sách | **Nút Run / Edit / Delete trên thẻ chỉ hiện khi rê chuột** (`opacity-0 group-hover`); dùng bàn phím vẫn focus vào được nhưng không nhìn thấy | `Card.vue` | Cao (a11y) |
| A2 | Danh sách | **Không lọc theo phạm vi** (Của tôi / Tổ chức / Được chia sẻ) dù backend đã có `space`; không sắp xếp (luôn mới tạo trước); agent chưa chạy lần nào vẫn ghi "0%" thành công; huy hiệu model 8px | `FilterBar.vue`; ảnh chụp (94 agent, phần lớn "0 · 0%") | Trung bình |
| A3 | Danh sách / trang agent | **Xoá không nói những gì sẽ ngừng**: lịch chạy lặng lẽ không chạy nữa nhưng vẫn hiện "active"; URL kích hoạt, widget, bản trên Gallery, người được chia sẻ — không được nêu; không khôi phục được (soft delete nhưng không có restore; memory bị xoá ngay) | `delete_agent`; `schedule_runner` lọc `Agent.is_active` | Cao |
| A4 | Tạo mới | **Tạo agent một bước xong quay về danh sách** (phải tự tìm agent vừa tạo); agent nhiều bước thì mở trang agent — không nhất quán | `new.vue` `onCreate` → `/agents` | Trung bình |
| A5 | Trang agent | **Đầu trang chiếm ~310px** (tên trùng ở thanh trên và H1 lớn, banner Gallery to): nội dung tab nào cũng bắt đầu ở nửa màn hình; Export / Delete chỉ có icon | Ảnh chụp mọi tab | Trung bình |
| A6 | Trang agent | **18 tab, 3/5 nhóm thu gọn mặc định**: Evals, Schedules, Widget… bị giấu; **không có chỗ nào cho biết agent này có gì** (tool, KB, lịch chạy, webhook, widget, người dùng chung, đang lỗi không) | `DetailNav.vue`; ảnh chụp | Trung bình |
| A7 | Run | Gợi ý chung chung cho mọi agent ("Research the latest trends in AI agents…"); chữ hướng dẫn tải file xám nhạt; chạy xong rời trang agent; **không thấy các run gần đây của agent** | `RunTab.vue`; axe | Trung bình |
| A8 | Configuration | **5 nút Save độc lập trên một trang dài** (Save Agent + output schema + guardrails + phê duyệt + cộng tác) — sửa prompt rồi bấm Save ở khối khác thì prompt không được lưu; **không cảnh báo khi rời trang có thay đổi chưa lưu**; 2 công tắc không có nhãn | `Form.vue` + 4 component; axe `button-name` ×2 | Cao |
| A9 | Mọi tab | Số "Success 100%" màu xanh ở sidebar thiếu tương phản (lỗi lặp lại ở mọi tab) | axe: 1 lỗi / tab trên 30/36 tab | Thấp–TB |
| A10 | Một số tab | Widget: ô chọn màu không có nhãn; Batch: "Table + template" thiếu tương phản; Evals: "3 cases" mờ; Optimize: tiêu đề cảnh báo mờ; danh sách: 2 ô lọc không nhãn, placeholder mờ, nút "New Agent" chữ trắng trên xanh 500 | axe | Thấp–TB |
| A11 | Không có | **Không nhân bản được agent** (chỉ Export rồi Import) | không có endpoint | Thấp–TB |
| A12 | Mô tả tab | Câu chữ kỹ thuật ("Golden test cases scored by assertions + an LLM judge", "Track performance, latency, and error rates") | `allNavItems` | Thấp |
| A13 | Team | Agent cá nhân không chuyển được thành của tổ chức (phải tạo lại) | `TeamTab.vue` | Thấp (quyết định sản phẩm) |

### 2.2 Đã kiểm và không phải lỗi

- **390px không cuộn ngang** ở danh sách, tạo mới, Run, Configuration, Chat, Evals, Schedules, Steps; menu bên thành ô chọn ở điện thoại.
- **Không có lỗi JS** trên 39 màn hình đã mở.
- **Agent nhiều bước** ẩn đúng các tab không áp dụng (Configuration, Knowledge, Examples, Memory, Optimize); link tới tab không có thì về tab đầu.
- **Quyền**: tab theo quyền (use / automate / manage) và theo gói của agent; xoá agent đang là bước của agent khác bị chặn (409 `AGENT_IS_A_STEP`).
- **Các tab đã làm mới gần đây** (Knowledge, Memory, Evals, Schedules, Webhooks, Widget, Batch, Steps) chỉ còn lỗi axe nhỏ (A10).

## 3. Thiết kế

### 3.1 Danh sách `/agents`

```
┌ Agents ─────────────────────────────────────────── [Import] [+ New agent] ┐
│ [🔍 Search]  [All | Mine | Acme | Shared with me]  Model ▾  Tool ▾  Sort ▾ │
│ ┌──────────────────────────────┐ ┌──────────────────────────────┐        │
│ │ Support Reply Drafter         │ │ Ops digest            ⚠ 2 failed │   │
│ │ Gemini 3.5 Flash-Lite · Yours │ │ 3 steps · Acme                   │   │
│ │ 4 tools · 1 KB · 🗓 1 schedule │ │ 🗓 daily · 🌐 widget on          │   │
│ │ Last run 2h ago · 92% of 11   │ │ Last run 9h ago · 60% of 5       │   │
│ │ [Run] [Chat]          [⋯]     │ │ [Run] [Chat]          [⋯]        │   │
│ └──────────────────────────────┘ └──────────────────────────────┘        │
└───────────────────────────────────────────────────────────────────────────┘
```

- **Phạm vi**: All / Mine / tổ chức / Shared with me (backend đã có `space`); **sắp xếp**: Recently used (mặc định), Newest, Name, Most runs.
- **Thẻ**: tên (link phủ thẻ), model hoặc "N steps", của ai; tool / KB / lịch chạy / widget đang bật; **lần chạy gần nhất** và tỉ lệ thành công **kèm số run** ("92% of 11"), chưa chạy thì ghi "Not run yet"; cảnh báo khi run gần đây lỗi.
- **Hành động luôn hiện**: Run, Chat; menu "⋯" (Edit, Duplicate, Export, Delete).
- Bộ lọc nằm trong URL (như Runs).

### 3.2 Tạo mới `/agents/new`

- Giữ ba lối vào (Gallery / từ đầu / nhiều bước). Tạo xong **mở trang agent ở tab Run**, kèm gợi ý "Try it".

### 3.3 Trang agent `/agents/:id`

- **Đầu trang gọn**: một dòng tên + mô tả rút gọn + dải chip (model hoặc số bước · của ai · N tool · N KB · lịch chạy · widget · trạng thái gần đây). Banner Gallery thu thành một dòng có nút "See what changes". Các nút trên thanh: Run · Chat · "⋯" (Publish, Duplicate, Export, Delete) có chữ.
- **Tab Overview mới** (Q1), mặc định cho người quản lý: agent có gì (instructions dùng prompt nào, model, tool, KB, lịch chạy, webhook, widget, người dùng chung, bản trên Gallery), sức khoẻ (run gần đây, lỗi gần đây, eval gần nhất), lối tắt sang tab tương ứng. Người chỉ có quyền "use" mở vào Run như hiện nay.
- **Menu bên**: mở sẵn nhóm có tab đang xem và các nhóm có thứ đang bật (vd. có lịch chạy thì mở "Automate & share"); mỗi mục có số khi có ý nghĩa (Schedules 2, Evals 1 suite…).
- **Run**: gợi ý theo mô tả của agent; chữ hướng dẫn đủ tương phản; **5 run gần nhất của agent** ngay dưới (link "All its runs" → `/runs?agent=`).
- **Configuration** (Q4): chia thành các mục có mục lục (Basics · Instructions · Model & tools · Limits · Output · Guardrails · Approvals · Collaboration). Form chính có **một thanh lưu dính đáy** ("Unsaved changes · Discard · Save"); các khối có dữ liệu riêng vẫn lưu riêng nhưng hiện trạng thái chưa lưu; **hỏi lại khi rời trang hoặc đổi tab** nếu còn thay đổi.
- **Xoá** (Q3): hộp xác nhận nêu những gì sẽ ngừng — N lịch chạy (bị tạm dừng, ghi rõ lý do), URL kích hoạt, widget, bản trên Gallery, N người được chia sẻ — và agent nào dùng nó làm bước (đang bị chặn, nêu tên). Nếu Q3 chọn "khôi phục": agent vào "Recently deleted" 30 ngày.
- **Nhân bản** (Q2): "Duplicate" tạo bản sao cấu hình (instructions hoặc liên kết prompt, model, tool, KB, giới hạn, output schema, guardrails, phê duyệt) — không sao chép memory, run, lịch chạy, webhook, widget, chia sẻ.
- Mô tả tab bằng lời thường (A12).

### 3.4 Nơi khác

| Nơi | Thay đổi |
|---|---|
| Dashboard | thẻ agent dùng cùng dữ liệu (lần chạy gần nhất, tỉ lệ kèm số run) |
| Admin `/admin/agents` | kiểm axe, giữ nguyên chức năng |
| `docs/features/agents.md` | thêm phần giao diện, xoá / nhân bản / Overview |
| Developers | ví dụ `duplicate`, `space`, `sort` |

## 4. Backend cần thêm

| Thay đổi | Ghi chú |
|---|---|
| `GET /agents`: `sort` (`recent` theo lần chạy gần nhất, `newest`, `name`, `runs`) và trả thêm `last_run_at`, `recent_failed` | Một subquery theo `idx_runs_agent (agent_id, created_at)` cho cả trang |
| `GET /agents/{id}/overview` | Đếm: lịch chạy đang bật, webhook, widget bật, KB, tool, người được chia sẻ, bản trên Gallery, agent dùng nó làm bước; run gần đây và lỗi gần đây; eval gần nhất |
| `DELETE /agents/{id}` | **Tạm dừng lịch chạy** của agent (`paused_reason = agent_deleted`) thay vì để chúng "active" mà không chạy; hộp xác nhận dùng `overview` |
| `POST /agents/{id}/duplicate` (Q2) | Theo quyền và phạm vi như tạo mới; tên "<tên> (copy)" |
| Khôi phục (Q3, nếu chọn) | `GET /agents/deleted`, `POST /agents/{id}/restore` trong 30 ngày; memory chỉ xoá khi hết hạn (job dọn dẹp) |

## 5. Giai đoạn

| Giai đoạn | Nội dung | Nghiệm thu |
|---|---|---|
| **AG0 — sửa lỗi** | A1 (hành động nhìn thấy khi focus / luôn hiện), A4 (tạo xong mở agent), A8 phần cảnh báo rời trang, A9–A10 (axe), "Not run yet" thay "0%", xoá thì tạm dừng lịch chạy | axe sạch mọi tab; E2E: tạo → mở agent; sửa rồi rời trang → hỏi lại |
| **AG1 — backend** | `sort` + `last_run_at`, `overview`, xoá tạm dừng lịch chạy, `duplicate` (Q2), khôi phục (Q3) | Test Postgres + đột biến; quyền / phạm vi tổ chức |
| **AG2 — giao diện** | §3.1–3.3: danh sách mới, đầu trang gọn + Overview, menu bên mở theo nội dung, Run có run gần đây, Configuration có mục lục + một thanh lưu, hộp xoá nêu ảnh hưởng, nhân bản | E2E thao tác thật trên tài khoản demo; axe; 390px; tối |
| **AG3 — nơi liên quan + tài liệu** | Dashboard, admin, `docs/features/agents.md`, Developers | E2E + axe |

## 6. Cần bạn quyết định

> **2026-10-25: bạn duyệt toàn bộ Q1–Q6 theo đề xuất.** Q3 được phân tích kỹ ở §7.

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q1 | Thêm tab **Overview** (agent có gì, sức khoẻ, lối tắt) làm tab mặc định cho người quản lý agent? | Có — người chỉ có quyền "use" vẫn vào Run |
| Q2 | Thêm **Duplicate** (sao chép cấu hình, không sao chép memory / run / lịch chạy / webhook / widget / chia sẻ)? | Có |
| Q3 | Xoá agent: **khôi phục được trong 30 ngày** ("Recently deleted"), hay chỉ hộp xác nhận nêu rõ ảnh hưởng? | Khôi phục 30 ngày (soft delete đã có sẵn; memory chỉ xoá khi hết hạn) |
| Q4 | **Configuration** chia mục có mục lục, form chính có một thanh lưu dính đáy, hỏi lại khi rời trang có thay đổi? | Có |
| Q5 | **Chuyển agent cá nhân thành của tổ chức** (tab Team) — hiện phải tạo lại? | Chưa làm đợt này: cần xử lý secret / tool / KB của phạm vi cá nhân; để một đợt riêng |
| Q6 | Danh sách: sắp xếp mặc định **"Recently used"** (lần chạy gần nhất) thay vì "mới tạo"? | Có |

## 7. Q3 — khôi phục agent đã xoá: phân tích

### 7.1 Hiện tại xoá làm gì (đã kiểm trong code)

| Thứ | Khi xoá hiện nay | Hệ quả cho việc khôi phục |
|---|---|---|
| Dòng agent | `is_active = false` (soft delete), **không có** thời điểm xoá, người xoá | Cần thêm `deleted_at`, `deleted_by` (migration mới, nullable) |
| Memory (ghi chú, những gì nó nhớ về từng người) | **Xoá ngay, không lấy lại được** | Phải giữ lại trong thời hạn khôi phục — nếu không, khôi phục ra một agent "mất trí nhớ" |
| Lịch chạy | Vẫn `is_active = true` nhưng bị bỏ qua (lọc theo `Agent.is_active`) → **hiện "active" mà không chạy** | Nếu khôi phục mà không xử lý: `next_run_at` đã ở quá khứ → bắn ngay một run ở lượt quét kế tiếp |
| URL kích hoạt (webhook) | Không đổi; gọi vào thì 404 vì agent không hoạt động | Khôi phục là tự hoạt động lại (token giữ nguyên) |
| Widget | Không đổi; trang công khai trả về rỗng vì agent không hoạt động; cache bị xoá | Tự hoạt động lại; phải xoá cache một lần nữa khi khôi phục |
| MCP / A2A (tab Connect) | Lọc theo `Agent.is_active` | Tự hoạt động lại |
| Chia sẻ trong tổ chức, KB, ví dụ, eval, phiên bản, chat, run | Giữ nguyên | Còn nguyên khi khôi phục |
| Bản trên Gallery | Là **bản chụp** (nội dung riêng), vẫn công khai; chỉ không đăng được phiên bản mới | Không đổi; hộp xoá nói rõ điều này |
| Agent dùng nó làm bước | Đã chặn xoá (409 `AGENT_IS_A_STEP`) | Không có trường hợp nào phải xử lý |
| Hạn mức số agent | Không có hạn mức theo gói | Khôi phục không thể vượt hạn mức |
| Tên trùng | Không có ràng buộc tên duy nhất | Khôi phục khi đã có agent cùng tên: không xung đột |
| **`runs.agent_id` → `ON DELETE CASCADE`** | — | **Không bao giờ được xoá hẳn dòng agent**: xoá là mất toàn bộ lịch sử run và chi phí. Dọn dẹp sau 30 ngày chỉ xoá dữ liệu riêng tư (memory), giữ dòng agent làm "bia mộ" như hiện nay |

### 7.2 Khôi phục ở đâu

1. **Ngay sau khi xoá:** toast "<tên> deleted — **Undo**" (khoảng 10 giây).
2. **Danh sách `/agents`:** mục **"Recently deleted (N)"** cuối trang → `/agents?view=deleted`. Mỗi dòng: tên, ai xoá, khi nào, **còn khôi phục được tới ngày nào**, những gì đã tạm dừng (N lịch chạy); nút **Restore** và **Delete now**.
3. **Mở link tới một agent đã xoá** (từ trang run, thông báo, bookmark): thay vì "not found", hiện "This agent was deleted on … by … — **Restore**" cho người có quyền khôi phục; người khác vẫn thấy "not found".

### 7.3 Ai được khôi phục

Đúng những người **có quyền quản lý agent nếu nó còn hoạt động**: agent cá nhân là chủ của nó; agent của tổ chức là chủ tổ chức / admin và người được giao quyền quản lý agent đó. Tổ chức đã bị xoá, hoặc người đó đã rời tổ chức → không thấy và không khôi phục được (giống mọi quyền khác).

### 7.4 Xoá làm gì (mới)

- `is_active = false`, ghi `deleted_at`, `deleted_by`.
- **Tạm dừng lịch chạy** đang bật (`paused_reason = agent_deleted`) để chúng không còn hiện "active" mà không chạy.
- **Giữ memory** trong 30 ngày.
- Hộp xác nhận nêu: N lịch chạy sẽ tạm dừng; URL kích hoạt, widget, MCP / A2A ngừng trả lời; bản trên Gallery vẫn còn nhưng không đăng phiên bản mới được; N người đang dùng chung mất quyền dùng; **khôi phục được trong 30 ngày**.
- Tuỳ chọn **"Delete now — can't be undone"**: xoá memory ngay, không khôi phục được — cho trường hợp cần xoá dữ liệu cá nhân ngay.

### 7.5 Khôi phục làm gì

- `is_active = true`, xoá `deleted_at` / `deleted_by`.
- **Lịch chạy bị tạm dừng do xoá được bật lại, tính lượt chạy kế tiếp từ bây giờ** (không chạy bù các lượt đã lỡ). Lịch chạy đã tạm dừng từ trước vì lý do khác giữ nguyên.
- URL kích hoạt, widget, MCP / A2A, chia sẻ, KB, memory: tự hoạt động lại như cũ; xoá cache widget.
- Ghi nhật ký tổ chức (`agent.restored`).
- Trả về những gì đã bật lại và **những gì không còn** (tool, prompt, KB đã bị xoá trong lúc agent nằm trong thùng rác) để trang agent nói ra.

### 7.6 Hết 30 ngày

Job hằng ngày (có khoá phân tán): agent có `deleted_at` quá 30 ngày và chưa dọn → **xoá memory**, ghi `purged_at`. Từ đó agent không còn trong "Recently deleted" và không khôi phục được. Dòng agent, run, chat giữ nguyên (như hiện nay với agent đã xoá).

### 7.7 Trường hợp biên

- **Agent đã xoá trước khi có tính năng này** (không có `deleted_at`, memory đã mất): **không** hiện trong "Recently deleted" và không khôi phục — không hứa điều không làm được.
- **Khôi phục và dọn dẹp chạy cùng lúc:** dọn dẹp chỉ nhận agent bằng `UPDATE … WHERE deleted_at < … AND purged_at IS NULL AND is_active = false RETURNING`; khôi phục chỉ nhận agent chưa dọn và chưa quá hạn. Hai thao tác không thể cùng thắng.
- **Xoá → khôi phục → xoá lại:** thời hạn 30 ngày tính lại từ lần xoá sau.
- **Run đang chạy lúc xoá:** giữ như hiện nay (chạy nốt).
- **Gói bị hạ trong lúc agent nằm trong thùng rác:** tính năng Pro (widget, webhook…) vẫn bị kiểm theo gói khi dùng như mọi lúc.

## 8. Tiến độ

### AG0 — xong (2026-10-25)

- **A1 — thẻ agent:** các nút Run / Edit / Delete hiện ra cả khi được focus bằng bàn phím (`group-focus-within`), không chỉ khi rê chuột; nhãn có tên agent ("Run Support Reply Drafter").
- **A2 (phần nhỏ):** agent chưa chạy ghi "Not run yet" thay cho "0%"; huy hiệu 8px lên 12px; huy hiệu model neutral / outline.
- **A4:** tạo agent (một bước hay nhiều bước) xong mở **trang agent ở tab Run**.
- **A8 (một phần):** Configuration hỏi lại khi **rời trang** hoặc đóng / tải lại tab trình duyệt mà còn thay đổi chưa lưu (đổi tab trong trang thì `KeepAlive` giữ nguyên nội dung). Trang tạo mới cũng vậy. Thanh lưu dính đáy để AG2.
- **A9–A10 — axe:**
  - số "Success" ở menu bên; màu tỉ lệ thành công dùng chung (`getSuccessRateColor`, sắc 700 / 300);
  - chữ hướng dẫn trong vùng thả file dùng chung (`FileDropZone`);
  - 4 công tắc trong Configuration và ô soạn System prompt có nhãn;
  - ô chọn màu của widget có nhãn;
  - tab trong Batch, số case trong Evals, cảnh báo trong Optimize đủ tương phản;
  - bộ lọc danh sách có nhãn; nút "New Agent" và trang tạo mới dùng `.primary-aa`.
- **Chuyển sang AG1:** "xoá thì tạm dừng lịch chạy" — làm cùng chỗ với khôi phục (§7), vì tạm dừng và bật lại phải đi đôi với nhau.

**Kiểm thử:**
- Typecheck 0 lỗi; eslint sạch.
- **E2E (tài khoản demo, thao tác thật):**
  - tạo agent từ đầu → mở thẳng `/agents/…#run`, không bị hỏi lại trên đường đi;
  - sửa Description rồi bấm sang Runs → hỏi "You have unsaved changes…" và ở lại trang; Save rồi rời → không hỏi; DB có mô tả mới;
  - focus nút Run trên thẻ → độ mờ từ 0 lên 1;
  - agent mới ghi "Not run yet".
- **Khảo sát axe lại toàn bộ:** danh sách, tạo mới, 18 tab × 2 agent, chế độ tối — **sạch** (trước đó 36/42 màn hình có lỗi).

### AG1 — xong (2026-10-25)

- **Migration `ag1t2r3a4s5h`** (mới, nullable):
  - `agents.last_run_at` (backfill từ run: 206/274 agent trên dev);
  - `deleted_at`, `deleted_by`, `purged_at`;
  - index một phần `idx_agents_trash`.
- **Thùng rác** (`core/agent_trash.py`, đúng §7):
  - `DELETE /agents/{id}` tạm dừng lịch chạy đang bật (`agent_deleted`) và giữ memory; `?now=true` xoá memory ngay;
  - `GET /agents/deleted` — agent bạn sẽ quản lý nếu nó còn hoạt động, kèm ai xoá, khôi phục được tới ngày nào, số lịch chạy đã tạm dừng;
  - `POST /agents/{id}/restore` — chỉ bật lại lịch chạy bị tạm dừng do xoá, lượt kế tiếp tính từ bây giờ; trả `schedules_resumed` và `prompt_missing`; ghi nhật ký tổ chức `agent.restored`;
  - `POST /agents/{id}/purge` — "Delete now" từ thùng rác;
  - `GET /agents/{id}` của agent trong thùng rác trả **410 `AGENT_DELETED`** (khi nào, ai, tới ngày nào) cho người được khôi phục; người khác vẫn 404;
  - job `purge_deleted_agents` hằng ngày lúc 04:23 UTC, có khoá Redis;
  - quyền: `access_to(..., include_deleted=True)`;
  - khôi phục và dọn dẹp đều nhận agent bằng một `UPDATE` có điều kiện.
- **Danh sách:** `sort` = `newest` (mặc định của API, giữ cho client hiện có) / `recent` / `name` / `runs`; cursor theo khoá cho thứ tự thời gian, cursor offset cho tên và số run; mỗi agent có `last_run_at` và `recent_failed` (run lỗi 7 ngày, không tính eval và run con).
- **`GET /agents/{id}/overview`** (người quản lý): prompt liên kết (còn hay đã mất), model, số tool, số bước, KB, lịch chạy đang bật / tạm dừng, webhook, widget, người được chia sẻ, bản trên Gallery, agent dùng nó làm bước, run 7 ngày, 3 lỗi gần nhất, eval gần nhất.
- **`POST /agents/{id}/duplicate`** (người quản lý): chép cấu hình và KB trong cùng phạm vi; không chép memory, run, lịch chạy, webhook, widget, chia sẻ, Connect; thành viên tạo bản sao thì được quyền quản lý nó.
- **Thay đổi hành vi:** `test_deleting_the_agent_deletes_its_memory` → `test_a_deleted_agent_keeps_its_memory_to_be_restored_unless_deleted_now`.

**Kiểm thử:**
- `tests/test_agents_trash_pg.py`: 13 test.
- Đột biến **16/16** bị bắt.
- Toàn bộ backend: **1716 qua**.
- **Chạy thật** (dev, tài khoản demo): tạo agent + lịch chạy → xoá → thùng rác ghi "you", 1 lịch chạy tạm dừng, tới 2026-11-24 → trang trả 410 → khôi phục, lịch chạy bật lại → overview → nhân bản "(copy)" → `recent` đưa hai agent mới lên đầu → "Delete now" dọn sạch.

### AG2 — xong (2026-10-25)

- **Danh sách (§3.1):**
  - bộ lọc nằm trong URL (`q`, `model`, `tool`, `space`, `sort`); mặc định "Recently used";
  - chọn phạm vi All / Mine / tên tổ chức;
  - thẻ mới: cả thẻ bấm được (link tên phủ thẻ), huy hiệu "N failed this week", dòng model hoặc số bước · của ai · số tool, "Last run X · Y% of N runs";
  - nút Run, Chat và menu "⋯" cho người quản lý (Edit, Duplicate, Delete);
  - trạng thái lỗi / trống / không khớp;
  - link "Recently deleted (N)" → `?view=deleted`.
- **Xoá an toàn (§7):**
  - hộp thoại `AgentDeleteModal` nói rõ cái gì dừng: lịch chạy tạm dừng, trigger URL, widget, người được chia sẻ, bản Gallery giữ lại;
  - chặn nếu agent đang là bước của agent khác; có ô "Delete it for good now";
  - xong thì toast có **Undo** trong 10 giây.
- **Recently deleted** (`AgentTrashList`): Restore (báo số lịch chạy bật lại, prompt Library đã mất) và "Delete now" có xác nhận; hiện số ngày còn lại.
- **Trang agent đã xoá:** 410 → màn hình "… was deleted" với Restore ngay tại chỗ; khôi phục xong agent hiện lại liền (ghi thẳng vào cache, không chờ refetch).
- **Trang agent (§3.3):**
  - **Overview** (Q1) là tab mặc định của người quản lý: run 7 ngày + tỉ lệ lỗi, lần chạy gần nhất, eval gần nhất, lỗi gần đây, "What it has" — mỗi dòng mở tab tương ứng;
  - header gọn: tên, mô tả một dòng, dòng facts; navbar có Run, Chat, "⋯" (Publish, Duplicate, Export, Delete);
  - menu bên mở sẵn nhóm đang có thứ bật (Automate, Improve) và hiện số ở Schedules / Knowledge / Steps; tên tab bằng lời thường;
  - tab Run: gợi ý theo mô tả agent, mục "Recent runs" 5 run gần nhất.
- **Configuration (A8):**
  - mục lục các phần (nút `scrollIntoView`, giữ hash là tab);
  - thanh lưu dính: "Unsaved changes" / "All changes saved", Discard, Test before saving, Save Agent (tắt khi không có thay đổi);
  - nút lưu của từng phần ghi rõ phần nào ("Save guardrails"…).
- **Gallery:** banner cập nhật thành một dòng.

**Kiểm thử:**
- Typecheck 0 lỗi; eslint sạch.
- **E2E (tài khoản demo, thao tác thật):**
  - danh sách mặc định "Recently used", tìm kiếm ghi vào URL;
  - "⋯" → Duplicate → mở `#config` của bản sao, KB được chép;
  - mục lục giữ tab; sửa → "Unsaved changes" → Discard trả lại giá trị → sửa và Save → DB có giá trị mới;
  - người quản lý vào thẳng Overview; nhóm Automate mở sẵn khi có lịch chạy; dòng Model mở Configuration;
  - tab Run: gợi ý theo mô tả, 5 run gần đây;
  - "⋯" → Delete: hộp thoại ghi "1 schedule pauses" → xoá → lịch chạy `agent_deleted` → Undo → agent và lịch chạy bật lại;
  - Recently deleted → Restore;
  - trang agent đã xoá → Restore → agent hiện lại (cả khi trước đó đã mở trang khi agent còn sống).
- **axe sạch** trên danh sách, Configuration, Overview, Run, hộp thoại xoá, Recently deleted, trang agent đã xoá, và chế độ tối ở 390px.
- **390px** (sáng và tối): không tràn ngang ở cả 4 màn hình.
- Không lỗi JavaScript trên trang.

### AG3 — xong (2026-10-25)

- **Dashboard:** "Your agents" dùng cùng dữ liệu và thứ tự với `/agents` ("Recently used", chung cache): mỗi dòng ghi "Last run X · Y% of N runs" hoặc "Not run yet", kèm huy hiệu "N failed" khi có run lỗi trong 7 ngày. Cả trang dùng `.primary-aa` (nút, link, huy hiệu trạng thái đủ tương phản).
- **Admin `/admin/agents` — lỗ hổng của AG1 đã bịt:**
  - trước đây admin "Activate" một agent trong thùng rác thì `is_active` bật nhưng `deleted_at` vẫn còn, lịch chạy vẫn tạm dừng `agent_deleted`, agent rời thùng rác nhưng không ai dọn;
  - giờ bật agent đang trong thùng rác **chính là khôi phục** (`restore_agent`): rời thùng rác, lịch chạy bật lại từ bây giờ; nhật ký admin ghi `restored` và `schedules_resumed`;
  - agent đã xoá hẳn (đã dọn, hoặc quá 30 ngày): **409 `AGENT_DELETED_FOR_GOOD`**;
  - admin tắt agent (kiểm duyệt) không phải là xoá, không vào thùng rác của ai;
  - sau khi đổi `is_active`, cache widget được xoá để widget dừng hoặc chạy lại ngay.
- **Admin — giao diện:**
  - API trả `deleted`: `in_trash` / `for_good` / `null`; cột trạng thái và chi tiết ghi "Deleted by owner" / "Deleted for good";
  - nút bật đổi thành **Restore** cho agent trong thùng rác, ẩn với agent đã xoá hẳn (cả trong menu);
  - hộp xác nhận không còn ghi sai "This action cannot be undone" (thêm `subtitle` vào `ConfirmAction`);
  - các nút chỉ có icon và các ô chọn có nhãn; placeholder và nút Clear đủ tương phản.
- **`docs/features/agents.md`:**
  - §2 thêm các cột `deleted_at`, `deleted_by`, `purged_at`, `last_run_at`;
  - §11 viết lại thành "Deleting and restoring" (xoá làm gì, khôi phục, dọn dẹp, ai được, admin, trong app);
  - §12 mới: các màn hình Agents;
  - §13 bảng API có `sort`, `space`, 410, `?now`, `deleted`, `restore`, `purge`, `overview`, `duplicate`.
- **Developers:**
  - ví dụ `GET /agents` thêm bộ lọc, `sort`, `last_run_at`, `recent_failed`; `GET /agents/{id}` nêu 410; `DELETE` nêu 30 ngày và `?now=true`;
  - thêm `GET /agents/deleted`, `POST /agents/{id}/restore`, `POST /agents/{id}/purge`, `POST /agents/{id}/duplicate`, `GET /agents/{id}/overview` — hình dạng phản hồi lấy từ API thật;
  - chữ "Base URL" đủ tương phản.
- `ScheduleOut.paused_reason` có thêm `agent_deleted`; danh sách lịch chạy hiện `paused_detail` sẵn có.

**Kiểm thử:**
- `test_an_admin_turning_on_a_deleted_agent_restores_it_or_refuses_if_gone_for_good`:
  - đột biến **7/7** bị bắt;
  - ba đột biến sống sót lúc đầu chỉ ra code thừa: kiểm tra `for_good` trùng với `restore_agent`, `pop`, `refresh` — đã bỏ;
  - thêm ca agent bật lại kiểu cũ (`deleted_at` còn).
- Typecheck 0 lỗi; eslint và ruff sạch.
- **E2E:**
  - demo: Dashboard 5 agent đúng thứ tự `sort=recent` của API;
  - Developers có các endpoint mới;
  - admin: agent trong thùng rác hiện "Deleted by owner" và nút Restore; agent đã xoá hẳn hiện "Deleted for good", không có nút bật, menu chỉ còn Publish;
  - Restore → hộp xác nhận "You can turn it off again" → DB bật, `deleted_at` rỗng, lịch chạy bật lại; thùng rác của chủ không còn nó, chủ mở được trang (200); agent đã xoá hẳn vẫn 404.
- **axe sạch** trên Dashboard, Developers, admin agents (có lọc) và hộp xác nhận, ở cả chế độ sáng và tối; Dashboard ở 390px không tràn ngang.

## 9. Monitoring và Alerts (2026-10-25)

Khảo sát hai tab trên tài khoản demo, agent "Browser Agent Demo" (21 run / 30 ngày): đọc code, API, ảnh chụp sáng / tối / 390px, axe. **axe sạch, 390px không tràn** — vấn đề nằm ở độ đúng của số liệu và ở chỗ người dùng không biết cài đặt có tác dụng hay không.

### 9.1 Monitoring — tìm thấy

| # | Vấn đề | Bằng chứng |
|---|---|---|
| M1 | **Trục X hiện số 0, 5, 10… 25** thay vì ngày | ảnh chụp; `x-axis="date"` nhưng chart không có `x-formatter` |
| M2 | **Tỉ lệ thành công tính run đang chạy / đang chờ là thất bại**: `avg(status == success)` trên mọi run, kể cả chưa xong | `analytics.py` `get_agent_analytics` |
| M3 | Ngày không có run hiện **0% thành công** → đường cong rơi xuống 0 mỗi ngày trống, trông như agent hỏng | ảnh chụp: một đỉnh 100% giữa hai đáy 0% |
| M4 | **Số run khác tab Overview**: Overview chỉ đếm run của chính agent (không tính run eval, không tính run làm bước của agent khác); Monitoring đếm hết | `overview` dùng `parent_run_id IS NULL AND origin <> 'eval'` |
| M5 | "Recent errors" gồm cả run **bị huỷ** (`TERMINAL - SUCCESS`) — huỷ không phải lỗi | cùng file |
| M6 | Đường cong làm mượt (`MonotoneX`) trên dữ liệu thưa tạo đỉnh giả; ba biểu đồ riêng (run, % thành công, chi phí) phải đọc chéo | ảnh chụp |
| M7 | Thời gian chỉ có **trung bình** (1m 5s) — một run dài kéo lệch; không có số run lỗi | |
| M8 | Người chỉ được dùng agent chỉ thấy **run của mình** nhưng tab không nói vậy | `everyone = access >= MANAGE` |
| M9 | Nút 7D / 30D / 90D không báo trạng thái chọn cho trình đọc màn hình; trạng thái trống không có lối đi tiếp | |

### 9.2 Alerts — tìm thấy

| # | Vấn đề | Bằng chứng |
|---|---|---|
| N1 | **Bấm nhanh hai ô thì ô sau xoá thay đổi của ô trước**: mỗi lần bấm gửi *toàn bộ* cài đặt lấy từ lần tải trước | `NotificationSettings.vue` `toggle()` |
| N2 | **Email không gửi** nếu tắt "Email notifications" chung của tài khoản (Settings → Notifications) — tab không nói | `tasks.py`: `setting.channel_email and user.email_notifications` |
| N3 | **Push không đến** nếu trình duyệt này chưa cho phép / chưa đăng ký — tab không nói, không có nút bật | `_send_web_push` cần subscription; đã có `usePushNotifications` |
| N4 | Không nói **run của ai** được báo (run bạn chạy, lịch chạy / webhook của bạn), batch chỉ báo một lần khi xong, bước của agent nhiều bước chỉ vào chuông | `tasks.py` |
| N5 | Mặc định báo **mọi run thành công** — agent chạy theo lịch tạo rất nhiều thông báo | `on_success` mặc định `true`; chưa có dòng cài đặt = báo hết |
| N6 | **Luật cảnh báo** (`/alerts`: tỉ lệ lỗi, lỗi liên tiếp, chi phí/ngày…) gắn được với agent nhưng tab Alerts của agent **không hiện** | `AlertRule.agent_id`; tab chỉ có `NotificationSettings` |
| N7 | Hai nhóm ô đánh dấu trơn, không có mô tả, không báo đã lưu | ảnh chụp |

### 9.3 Đề xuất

**MN0 — số liệu đúng (backend):**
- chỉ đếm run của chính agent (giống Overview); trả thêm số run eval và số lần làm bước của agent khác để hiện riêng (M4);
- tỉ lệ thành công chỉ trên run **đã xong**; ngày không có run trả `null` (M2, M3);
- mỗi ngày trả số thành công / lỗi; thêm số lỗi, thời gian trung vị và p95 (M7);
- "Recent errors" chỉ lỗi và quá giờ, không tính huỷ (M5);
- trả `scope`: `everyone` / `yours` (M8).

**MN1 — tab Monitoring:**
- hàng số: Runs, Failed (kèm %), Typical time (trung vị, p95 phụ), Cost; dòng ghi "Everyone's runs" hoặc "Your runs", và "+N eval runs · ran N times as a step";
- **một biểu đồ cột chồng** run thành công / lỗi mỗi ngày, trục X là ngày (M1, M6); biểu đồ chi phí cột; bỏ biểu đồ % thành công riêng;
- lỗi gần đây kèm link "All failed runs" → `/runs?agent=…&status=error`;
- chọn khoảng thời gian `aria-pressed`, nhãn "7 days / 30 days / 90 days"; trạng thái trống có nút Run (M9).

**MN2 — tab Alerts:**
- mỗi lần bấm chỉ gửi **đúng ô vừa đổi**, giữ trạng thái tại chỗ, báo "Saved" (N1);
- ghi rõ báo về run nào (N4);
- Email: nếu email chung đang tắt → cảnh báo kèm link tới Settings (N2);
- Push: hiện trạng thái trình duyệt này (chưa hỗ trợ / bị chặn / chưa bật) và nút **"Allow in this browser"** (N3);
- mục **"Alert rules for this agent"**: luật đang gắn với agent (bật / tắt, lần kích hoạt gần nhất), vài lần kích hoạt gần nhất, nút "New rule for this agent" mở `/alerts/new?agent=…` đã điền sẵn; gói Free thấy lời mời nâng cấp như các tính năng Pro khác (N6);
- chia thành các khối có tiêu đề và mô tả (N7).

**MN3 — kiểm thử và tài liệu:** test backend + đột biến, E2E thao tác thật trên tài khoản demo, axe sáng / tối, 390px; cập nhật `docs/features/agents.md` §12 và `docs/features/alerts.md`.

### 9.4 Cần bạn quyết định

> **2026-10-25: bạn chọn Q7–Q9 theo đề xuất.**

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q7 | Mặc định có còn báo **mỗi run thành công** không (N5)? Đổi mặc định ảnh hưởng người chưa từng chỉnh cài đặt | Chỉ báo **lỗi và quá giờ** theo mặc định; ai đã chỉnh thì giữ nguyên |
| Q8 | Monitoring đếm run theo cách của Overview (không tính eval và run làm bước), hiện số kia riêng (M4)? | Có |
| Q9 | Hiện **luật cảnh báo của agent** ngay trong tab Alerts (N6)? | Có — trang `/alerts` vẫn là nơi xem tất cả |

### 9.5 Tiến độ — MN0–MN3 xong (2026-10-26)

- **MN0 (backend):**
  - `GET /analytics/agents/{id}` đếm đúng như Overview (Q8); trả thêm `scope`, `succeeded`, `failed`, `median_duration_ms`, `p95_duration_ms`, `eval_runs`, `step_runs`, `daily` (thành công / lỗi / khác / chi phí mỗi ngày);
  - tỉ lệ thành công chỉ trên run đã xong, `null` khi chưa có (cả theo ngày); lỗi gần đây không tính run huỷ;
  - thông báo run mặc định chỉ lỗi và quá giờ (Q7): migration `mn0n1o2t3i4f` đổi mặc định và tắt "success" ở các dòng trùng y bộ mặc định cũ (dev: 24 → 2 dòng còn bật — 2 dòng người dùng đã chỉnh); worker dùng `DEFAULTS` khi chưa có dòng;
  - `PUT …/notification-settings` chỉ đổi trường được gửi; lần đầu hai yêu cầu cùng lúc không lỗi (`_settings_for` đọc lại dòng yêu cầu kia vừa tạo);
  - `GET /alerts/rules` và `/alerts/events` nhận `?agent_id=` (vẫn chỉ của bạn).
- **MN1 — Monitoring:**
  - dòng "Everyone's / Your runs of this agent";
  - 4 số: Runs, Failed (% của run đã xong), Typical time (trung vị, 95%), Cost (model);
  - "Not counted above: +N eval runs · ran N times as a step";
  - biểu đồ cột chồng mỗi ngày, trục X là ngày, số nhãn vừa bề rộng; mô tả bằng lời cho trình đọc màn hình;
  - chi phí mỗi ngày (cột); lỗi gần đây + "All failed runs";
  - chọn 7 / 30 / 90 ngày có `aria-pressed`; trạng thái trống có "Run it" và "Last 90 days".
- **MN2 — Alerts:**
  - "Run alerts": Fails / Runs out of time / Finishes successfully (tắt sẵn, có lý do) × In the app / Email / Browser push;
  - mỗi ô lưu riêng, hiện ngay, báo "Saved";
  - email tắt ở tài khoản → cảnh báo + link; push: chưa hỗ trợ / bị chặn / bật rồi / "Allow in this browser";
  - "Alert rules" (Q9): luật của agent (bật / tắt, "Paused"), lần kích hoạt gần nhất, "New rule for this agent" → `/alerts/new?agent=` đã điền agent, xong quay về tab; gói Free thấy lời mời;
  - `RuleCard` (dùng chung với `/alerts`): công tắc và nút có nhãn, luật tạm dừng ghi "Paused" thay vì làm mờ.
- Chú thích biểu đồ (mọi biểu đồ) đủ tương phản ở chế độ tối.
- **MN3 — tài liệu:**
  - `docs/features/agents.md` §12 thêm Monitoring và Alerts;
  - `docs/features/alerts.md` sửa tiền tố `/alerts` (trước ghi sai `/alert-rules`), thêm `agent_id` và tab của agent;
  - `docs/api/reference.md` ghi cách cập nhật từng trường và mặc định.

**Kiểm thử:**
- `tests/test_agent_monitoring_pg.py`: 9 test.
- Đột biến **19/19** bị bắt; ba đột biến sống sót lúc đầu đã được bổ sung test:
  - thời gian của run huỷ;
  - bước của eval;
  - hai yêu cầu đầu tiên cùng lúc.
- Hai test cũ giả định run thành công luôn báo, nay bật "success" như người dùng làm.
- Typecheck 0 lỗi; eslint, ruff sạch.
- **E2E (tài khoản demo, thao tác thật):**
  - Monitoring khớp API (21 run, 2 lỗi, 2.7s / 1m 51s); trục X ghi ngày (Sep 27 … Oct 25; 390px còn 3 nhãn); "7 days" `aria-pressed`;
  - agent mới: trạng thái trống → "Run it" mở tab Run;
  - Alerts: mặc định lỗi + quá giờ; bấm liền "Finishes successfully" rồi "Email" → DB có cả hai, "Saved";
  - tắt email tài khoản → hiện cảnh báo; bật push → báo trạng thái trình duyệt;
  - "New rule for this agent" → form điền sẵn agent → tạo → về tab, luật hiện ra; gạt tắt → "Paused", DB tắt.
- **axe sạch** sáng / tối, 1440 và 390px; 390px không tràn ngang; không lỗi JavaScript.
