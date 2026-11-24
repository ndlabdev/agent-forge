# Runs — kế hoạch nâng cấp UI/UX

> 2026-10-25. Rà soát trên code, dữ liệu dev và trình duyệt (tài khoản demo; 1440px, 390px, chế độ tối; axe WCAG 2.2 AA).
> Đồng bộ với các màn hình đã làm mới: Knowledge Bases, Custom Tools, MCP Servers, Prompt Library.

## 1. Hiện trạng đã kiểm

### 1.1 Danh sách run đang trộn mọi nguồn

Dữ liệu dev: 5.159 run.
- **Tạo từ lịch chạy:** 2.155 run.
- **Lượt chat:** 183 run, cộng 12 run của widget.
- **Run con:** 248 run (do bước của agent nhiều bước hoặc do agent gọi agent).
- **Run của batch:** 100 run.
- **Webhook / MCP:** 11 run.

Tất cả nằm chung trong "Run History", và thẻ run **không cho biết run đến từ đâu**: chỉ run research có nhãn riêng. Cũng không có bộ lọc theo nguồn hay tìm theo nội dung. Hệ quả: người dùng có lịch chạy mỗi giờ sẽ không tìm được run mình tự chạy.

### 1.2 Lỗi và chỗ thiếu (có bằng chứng)

| # | Màn hình | Vấn đề | Bằng chứng | Mức |
|---|---|---|---|---|
| R1 | Danh sách | **Không phân biệt nguồn**: chat, lịch, batch, bước của agent nhiều bước, widget, webhook, MCP đều trông giống nhau; không lọc theo nguồn | §1.1; `RunCard` chỉ có nhãn Research | Cao |
| R2 | Danh sách | **Không tìm được theo nội dung** (task); bộ lọc không nằm trong URL (quay lại hoặc chia sẻ thì mất) | `list_runs` không có `q`; chỉ `?schedule=` | Trung bình |
| R3 | Danh sách | **Không tự cập nhật**: run đang chạy vẫn hiện "Running" cho tới khi tải lại trang | `useRunsQuery` không có `refetchInterval` | Trung bình |
| R4 | Danh sách | **Chế độ Compare không dùng được bằng bàn phím**: thẻ là `<a>` không có `href`, chọn bằng sự kiện click; ô chọn là `div` | tabIndex 0, href rỗng; bấm Tab không tới thẻ | Cao (a11y) |
| R5 | Danh sách | **Thời lượng sai định dạng**: "11113.6s" (run chờ phê duyệt 3 giờ); không có giờ/phút | `formatDuration` chỉ có ms / s | Trung bình |
| R6 | Danh sách (390px) | Thẻ chật: task bị cắt sau 3 chữ, tên agent xuống 3 dòng, giờ bị cắt "1…" | Ảnh chụp 390px | Trung bình |
| R7 | Mọi trang | **axe:** huy hiệu trạng thái (Success/Error/Timeout) và nhãn agent thiếu tương phản; 2 ô lọc không có nhãn; placeholder bộ lọc mờ; dòng gợi ý Compare thiếu tương phản; các nút xem / mã nguồn trong Result không có tên; huy hiệu 8px ở trang Compare và trong lỗi | axe list, compare, detail (×5 loại run), tối | Trung bình |
| R8 | Chi tiết | **Tiêu đề chung chung** "Run Detail"; ngày dạng Mỹ "10/20/2026, 11:24:08 PM"; nội dung chỉ chiếm `max-w-3xl` (nửa phải trống ở 1440px) | Ảnh chụp | Thấp–TB |
| R9 | Chi tiết | **Không dẫn về nơi run bắt đầu**: lượt chat không có link về cuộc hội thoại, run của lịch / batch không có link, run con thì chỉ có cây run | `RunOut` không có `session_id`, `batch_id` | Trung bình |
| R10 | Chi tiết | **"Re-run" gây hiểu nhầm**: hiện cả ở run con của một bước (chạy lại riêng lẻ, mất ngữ cảnh), run của eval và lượt chat (chạy lại tin nhắn cuối, mất cả cuộc hội thoại) | `canRerun` chỉ xét trạng thái | Trung bình |
| R11 | Chi tiết | **Lỗi không nói cần làm gì**: huy hiệu "Error" 8px lặp lại tiêu đề; lỗi quota, thiếu tool, hết giờ không có hành động tiếp theo | `ErrorCard` + `classifyError` | Trung bình |
| R12 | Chat | **Không mở thẳng được một cuộc hội thoại** qua URL (để run dẫn về) | `ChatPanel` giữ phiên trong `ref` | Thấp |

### 1.3 Đã kiểm và không phải lỗi

- **390px không cuộn ngang** ở danh sách và chi tiết; chỉ là thẻ bị chật (R6).
- **Run của eval không nằm trong danh sách** (đã lọc ở backend); trang chi tiết có nhãn "eval".
- **Nút đánh giá** 👍/👎 đã có nhãn.
- **Quyền:** danh sách chỉ có run của bạn trên agent bạn còn dùng được; "Everyone's runs" chỉ cho người quản lý agent (`core/run_access`).

## 2. Định hướng

1. **Cùng "ngôn ngữ"** với các trang đã làm mới:
   - `.primary-aa`;
   - trạng thái bằng chữ, đủ tương phản;
   - đủ trạng thái rỗng / không khớp / đang tải / lỗi;
   - chữ tối thiểu 12px.
2. **Run nào cũng nói nó từ đâu tới và dẫn về đó**: hội thoại, lịch, batch, run cha.
3. **Tìm được run mình cần**: tìm theo nội dung, lọc theo nguồn, bộ lọc trong URL, danh sách tự cập nhật.
4. **Kết quả là chính**: trang chi tiết mở ra là thấy câu trả lời; các bước, trace và nguồn ở tab.
5. **Không có hành động gây hiểu nhầm**: "Run again" chỉ ở nơi nó đúng nghĩa.

## 3. Thiết kế

### 3.1 Danh sách `/runs`

```
┌ Runs ─────────────────────────────────────────── [Compare] [+ New run] ┐
│ [🔍 Search what was asked]                                              │
│ Source: [All ▾]  Agent: [All ▾]  Model ▾  Time ▾        Clear filters  │
│ [All 121] [Success 96] [Failed 12] [Running] [Awaiting approval] [Timed out 13] │
│ ┌──────────────────────────────────────────────────────────────────┐  │
│ │ ● How do I export all my notes…                     ✓ Success    │  │
│ │   Support Reply Drafter · 💬 Chat · 28m ago · 6.6 s · 1 credit    │  │
│ ├──────────────────────────────────────────────────────────────────┤  │
│ │ ● Daily summary of new tickets                       ✗ Failed     │  │
│ │   Ops bot · 🗓 Schedule "Every morning" · 2h ago                  │  │
│ │   AI provider quota is used up — resets in 14 h                   │  │
│ └──────────────────────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────────────────┘
```

- **Nguồn** (`source`, backend tính): `Started here` (Run, New run, Re-run), `Chat`, `Schedule`, `Batch`, `Step` (run do một bước hoặc agent khác tạo), `Widget`, `Webhook`, `API` (MCP / A2A). Mỗi thẻ có nhãn nguồn.
- **Mặc định ẩn run con** (Step): chúng hiện dưới run cha. Chọn "Step" trong bộ lọc Source để xem riêng (Q1).
- **Tìm** theo nội dung task (`q`, không phân biệt hoa thường, ký tự LIKE được escape).
- **Bộ lọc nằm trong URL** (`?q=&source=&status=&agent=&model=&time=`), giữ được khi quay lại và chia sẻ được.
- **Run lỗi** có một dòng lý do ngắn ngay trên thẻ.
- **Tự cập nhật** mỗi 5 giây khi có run đang chạy, chờ hoặc đang đợi phê duyệt trong trang.
- **Compare bằng ô chọn thật** (checkbox có nhãn, dùng được bàn phím); thanh "Compare N runs" dính ở cuối; tối đa 5 run.
- **390px:** task 2 dòng, dòng phụ xuống hàng gọn, trạng thái là chữ.

### 3.2 Chi tiết `/runs/:id`

```
┌ ← Runs ─────────────────────────────────────── [Run again] [Export ▾] ┐
│ How do I export all my notes, and how long is the link valid?          │
│ ✓ Success · Support Reply Drafter · 💬 from a conversation (open) ·    │
│ Oct 25, 15:30 · 6.6 s · 1 credit                                       │
│ [ Result | Steps (2) | Trace | Sources (1) | Details ]                │
├─────────────────────────────────────────────────────────────────────────┤
│ (Result)  câu trả lời, file tạo ra, artifact; đánh giá; Use as example │
└─────────────────────────────────────────────────────────────────────────┘
```

- **Tiêu đề là task** (cắt 2 dòng, "Show all"); dòng tóm tắt: trạng thái, agent, **nguồn kèm link** (hội thoại `?session=`, lịch, batch, run cha), thời điểm (giờ địa phương, dạng "Oct 25, 15:30"), thời lượng, credit.
- **Tab trong URL** (`useTabHash`):
  - **Result:** đang chạy thì là luồng trực tiếp; chờ phê duyệt thì là hộp phê duyệt; xong thì là kết quả, file, artifact; lỗi thì là thẻ lỗi có hành động. Kèm đánh giá, "Use as example", "Add to test suite".
  - **Steps (N):** các bước, tool, guardrail, tool bị thiếu, trình duyệt; với agent nhiều bước là các bước và run con; cây run.
  - **Trace:** thác thời gian và trace truy hồi.
  - **Sources (N):** nguồn đã trích, mở đúng đoạn trong KB (KB3).
  - **Details:** model, token, chi phí, credit, chi phí truy hồi, prompt và phiên bản, nguồn, id, các mốc thời gian.
- **"Run again"** chỉ cho run bạn bắt đầu ở cấp trên cùng, và **không** cho lượt chat, run con, run eval (Q2). Lượt chat thì có "Open conversation"; run con thì có "Open the run it belongs to".
- **Lỗi có hành động**: quota → khi nào reset; tool bị thiếu → mở cấu hình agent; hết giờ → giới hạn thời gian của gói; lỗi khác → Run again. Bỏ huy hiệu 8px lặp lại.
- **Thời lượng**: "3 h 5 min"; nếu run từng chờ phê duyệt thì ghi rõ (nếu đo được).

### 3.3 Compare `/runs/compare`

- Huy hiệu và chữ đủ tương phản (bỏ 8px); "tốt hơn" không chỉ bằng màu xanh mà kèm chữ ("fastest", "fewest tokens").
- Mỗi cột có tiêu đề là task rút gọn và link về run.

### 3.4 Nơi khác có liên quan

| Nơi | Thay đổi |
|---|---|
| Chat | `?session=` mở thẳng một hội thoại (để run dẫn về) |
| Dashboard — Recent runs | Dùng cùng thẻ run (nguồn, trạng thái bằng chữ) |
| Tab Run của agent, Monitoring, Schedules, Batch, Webhook deliveries | Link tới run giữ nguyên; trang Runs nhận `?agent=` để "View all runs" của agent |
| `formatDuration` (dùng chung) | Thêm giờ / phút — sửa luôn mọi nơi dùng nó |
| `docs/features/runs.md` | Thêm mục giao diện, nguồn, bộ lọc |

## 4. Backend cần thêm (nhỏ)

| Thay đổi | Ghi chú |
|---|---|
| `GET /runs` thêm `q` | `ILIKE` trên `task`, escape; dùng trong phạm vi run của bạn (đã có index theo user và thời gian) |
| `GET /runs` thêm `source` | `chat` (có chat message), `schedule`, `batch`, `step` (`parent_run_id`), `widget`, `webhook`, `api` (mcp / a2a), `manual` (còn lại). Mặc định loại `step` |
| `RunListOut` / `RunOut` thêm `source`, `session_id`, `batch_id`, `parent_run_id` (list) | Tính bằng subquery / cột có sẵn, một truy vấn cho cả trang |
| `counts` theo cùng bộ lọc `q` / `source` | Đếm trạng thái khớp với danh sách |

## 5. Giai đoạn

| Giai đoạn | Nội dung | Nghiệm thu |
|---|---|---|
| **R0 — sửa lỗi** | R3 tự cập nhật; R4 Compare bằng checkbox; R5 thời lượng; R7 axe (tương phản, nhãn); R10 Re-run đúng chỗ; R11 bỏ huy hiệu trùng | Bun test cho `formatDuration`; E2E: Compare bằng bàn phím; axe sạch phần đã sửa |
| **R1 — backend** | `q`, `source`, `session_id` / `batch_id` / `parent_run_id`, counts theo bộ lọc | Test Postgres và đột biến; phạm vi quyền giữ nguyên |
| **R2 — giao diện** | §3.1–3.3: danh sách mới (tìm, nguồn, URL, thẻ, 390px), chi tiết có tab và link về nguồn, lỗi có hành động, Compare | E2E trên tài khoản demo (thao tác thật), axe sạch, 390px, tối |
| **R3 — nơi liên quan + tài liệu** | Chat `?session=`, Recent runs, "View all runs" của agent, `docs/features/runs.md` | E2E: từ run mở đúng hội thoại |

## 6. Quyết định

> **Đã chốt (2026-10-25):** cả Q1–Q4 theo đề xuất.

| # | Câu hỏi | Đề xuất (mặc định khi triển khai) |
|---|---|---|
| Q1 | Mặc định **ẩn run con** (do bước hoặc agent khác tạo) khỏi danh sách? | Có — chúng hiện dưới run cha; lọc "Step" để xem riêng |
| Q2 | **"Run again"** chỉ cho run bạn tự bắt đầu ở cấp trên cùng (không cho lượt chat, run con, eval)? | Có — lượt chat thì "Open conversation", run con thì mở run cha |
| Q3 | Trang chi tiết dùng **tab** (Result / Steps / Trace / Sources / Details) thay cho một cột dài? | Có, Result là tab mặc định |
| Q4 | Đổi tên trang "Run History" thành **"Runs"** (khớp menu)? | Có |

## 7. Tiến độ

> **2026-10-25: bạn xác nhận Q1–Q4 theo đề xuất** (đã có trong R1 `a9af984` và R2 `fbebe06`).

### R0 — xong (2026-10-25)

- **R3 — tự cập nhật:** danh sách làm mới mỗi 5 giây khi trong trang có run đang chờ, đang chạy hoặc đợi phê duyệt.
- **R4 — Compare bằng checkbox thật:**
  - mỗi thẻ có `UCheckbox` có nhãn "Compare: <task>", và cả thẻ là `<label>` của nó;
  - đủ 5 run thì các ô còn lại bị khoá;
  - ở chế độ thường, cả thẻ là một link (như thẻ KB và Custom Tools).
- **R5 — thời lượng:** `formatDuration` có phút và giờ ("4m 12s", "3h 5m"), sửa cho mọi nơi dùng nó (danh sách, chi tiết, Compare, Monitoring, Analytics, admin).
- **R7 — axe:**
  - huy hiệu trạng thái dạng outline;
  - pill trạng thái outline, có `aria-pressed`, số đếm 12px;
  - ô lọc có nhãn, placeholder đậm hơn (cả ô chọn agent dùng chung);
  - nút "New Run" và "Compare" trong `.primary-aa`;
  - nút xem / mã nguồn / copy trong Result có tên;
  - các huy hiệu 8–10px ở Compare, Steps và lỗi lên 12px;
  - chip tool đỏ/xanh đậm hơn;
  - nút "View run" trong toast thông báo là neutral.
- **Compare:** "tốt nhất" không chỉ bằng màu (· fastest / fewest / cheapest).
- **R10 — Re-run:** không hiện cho run con, run eval, run widget (R1 thêm lượt chat và chặn ở backend).
- **R11:** bỏ huy hiệu "Error" lặp lại khi lỗi không thuộc loại nào.
- **Lint:** sửa 4 lỗi lint có từ trước trong `ResultCard` và `LiveStream`.

**Kiểm thử:**
- `formatDuration`: 4 test bun.
- Typecheck 0 lỗi; eslint sạch.
- **E2E (tài khoản demo, thao tác thật):**
  - chạy một run thật từ tab Run → danh sách tự đổi "Pending" sang "Success" mà không tải lại trang;
  - Compare chỉ bằng bàn phím (Tab, Space) → 5 run được chọn, ô thứ 6 bị khoá, lựa chọn giữ nguyên qua lần làm mới → trang Compare ghi "fastest / fewest / cheapest";
  - run chờ phê duyệt 3 giờ hiện "3h 5m";
  - run con và run eval không có Re-run;
  - axe sạch: danh sách, chế độ Compare, chi tiết (sáng và tối).

### R1 — xong (2026-10-25)

- **`source` cho mỗi run** (`api/v1/runs._source_of_run`): một biểu thức SQL dùng chung cho danh sách, số đếm, trang chi tiết và chặn Run again. Lấy giá trị đầu tiên khớp, theo thứ tự `eval` → `step` → `widget` → `webhook` → `api` (mcp / a2a) → `schedule` → `batch` → `chat` (có chat message) → `manual`.
  - Widget đứng trước chat vì hội thoại của khách trên website cũng tạo chat message.
- **`GET /runs`:**
  - `q` (tìm trong task, không phân biệt hoa thường, ký tự LIKE được escape, tối đa 200 ký tự);
  - `source` (8 giá trị, không có `eval`);
  - mặc định **ẩn run con** (Q1);
  - số đếm theo cùng bộ lọc.
- **List và detail trả thêm** `source`, `session_id` (cuộc hội thoại của một lượt chat — `idx_chat_messages_run`), `batch_id`, `parent_run_id`.
- **`POST /runs/{id}/rerun`** từ chối run con, lượt chat, run eval và câu hỏi của khách widget: `409 RUN_NOT_ON_ITS_OWN`, kèm câu nói nên làm gì thay thế (Q2).
- **Hiệu năng** trên dữ liệu dev (3.038 run của một người): lọc theo nguồn 3,6 ms, tìm kiếm 2,5 ms.

**Kiểm thử:**
- `tests/test_runs_ui_pg.py`: 11 test — nguồn của từng loại run, lọc theo nguồn và số đếm, tìm kiếm (escape, không phân biệt hoa thường, kết hợp bộ lọc), run của người khác, trang chi tiết, chặn Run again ×4, Run again run của bạn.
- Đột biến 12/12 bị bắt. Lần đầu sống 1 ("chat trước schedule", vì không có run nào vừa là lượt chat vừa thuộc lịch chạy); đã thay bằng trường hợp có thật: run widget có chat message.
- Toàn bộ backend: **1695 qua**.

### R2 — xong (2026-10-25)

- **Danh sách** (`pages/runs/index.vue`, `components/run/FilterBar.vue`, `Card.vue`):
  - tiêu đề "Runs" (Q4);
  - **tìm theo nội dung** (debounce 350 ms);
  - bộ lọc **Source**, Agent, Model, Time; pill trạng thái "Success / Failed / Running / Awaiting approval / Timed out";
  - **mọi bộ lọc nằm trong URL** (`?q=&source=&status=&agent=&model=&time=&schedule=&everyone=`), giữ được khi quay lại và tải lại;
  - mỗi thẻ: task 2 dòng, trạng thái bằng chữ, agent, **nguồn**, thời gian, thời lượng, credit, và một dòng lý do khi lỗi;
  - ô lọc 2 cột ở 390px;
  - có trạng thái lỗi kèm "Try again".
- **Chi tiết** (`pages/runs/[id].vue`, `DetailHeader.vue`, `DetailsPanel.vue` mới):
  - task là tiêu đề;
  - một dòng tóm tắt: trạng thái, agent, **nguồn kèm link về** (hội thoại, run cha, lịch, batch, widget, webhook, connect, evals), giờ địa phương ("Oct 25, 15:30"), thời lượng, credit, prompt;
  - **tab trong URL** (Q3): Result / Steps (N) / Trace / Sources (N) / Details;
  - nút "Open conversation" (lượt chat), "The run it belongs to" (run con), "Run again" (chỉ khi được phép);
  - **lỗi có việc nên làm**: hết giờ → Plans; quota → Provider keys; credit → Credits; tool thiếu hoặc model từ chối → cấu hình agent.
- **`utils/runs.ts`** (mới): nhãn nguồn, link về nơi bắt đầu, `canRunAgain`, `errorNext`, bộ lọc ↔ URL, `runTime`.

**Kiểm thử:**
- 14 test bun (`utils/runs.ts`, `formatDuration`).
- Typecheck 0 lỗi; eslint sạch.
- **E2E (tài khoản demo, thao tác thật):**
  - tìm "export all my notes" → 2 run, khớp DB; URL `?q=…`; tải lại vẫn giữ;
  - Clear filters làm sạch URL;
  - Source = Chat → mọi thẻ có nhãn "Chat";
  - trang một lượt chat: "Chat — from a conversation", 5 tab (hash đúng);
  - "Open conversation" → `/agents/…?session=…#chat`, hiện đúng lượt chat;
  - Source = Step → 10 run, khớp DB; "The run it belongs to" → run cha; không có Run again;
  - run lỗi do model từ chối → gợi ý kèm nút "Its model".
  - axe sạch: danh sách, từng tab, run lỗi, chế độ tối.
  - 390px không cuộn ngang.

### R3 — xong (2026-10-25)

- **Chat** (`components/chat/ChatPanel.vue`): `?session=…` mở thẳng một hội thoại; hội thoại đang mở được giữ trong URL.
- **Dashboard — Recent runs:** ghi nguồn; chữ đủ tương phản.
- **Tab Monitoring của agent:** link "all its runs" → `/runs?agent=…`.
- **`docs/features/runs.md`:** thêm phần nguồn của run, quy tắc Run again (`RUN_NOT_ON_ITS_OWN`), bộ lọc mới của `GET /runs` và các màn hình.

### Làm thêm (2026-10-25, theo đề xuất)

- **Thời gian chờ phê duyệt** (§3.2):
  - `GET /runs/{id}` trả `waited_ms` = tổng thời gian các yêu cầu phê duyệt của run chờ người quyết; yêu cầu chưa quyết tính tới hiện tại nhưng không quá timeout của nó;
  - dòng tóm tắt: "3h 5m (2h waiting for approval)";
  - tab Details tách "Waiting for approval" và "Working".
- **Compare** (§3.3): tiêu đề mỗi cột là task kèm link về run (bỏ hàng "Task" bị lặp); khung kết quả ghi task thay cho id; nút quay lại có nhãn.
- **Khung chat, axe:**
  - một dòng hội thoại không còn là nút chứa nút: nút chọn phủ cả dòng, nút "..." đứng riêng và hiện ra khi focus bằng bàn phím;
  - hội thoại đang mở có `aria-current`;
  - chữ đủ tương phản;
  - trang agent dùng `.primary-aa` (mục đang chọn, các nút);
  - link quay lại `/agents` có nhãn; chữ cái đầu ở avatar đậm hơn.
  - **Còn lại:** nhóm menu sidebar (Library, Insights) — Nuxt UI `NavigationMenu` tự render một `span` có `aria-expanded` bên trong nút thật. Lỗi của thư viện, không vá.
- **Kiểm thử:**
  - 1 test Postgres (`waited_ms`); đột biến 4/4 bị bắt; toàn bộ backend **1696 qua**;
  - E2E: chọn hội thoại, Tab tới "..." và mở menu Rename / Delete bằng bàn phím; cột Compare; run chờ 3 giờ; chạy lại E2E R2 vẫn đạt;
  - axe sạch ở chat (sáng và tối) và Compare.

## 8. By piece of work (2026-11-24)

The list showed every run: a 100-row list was 100 near-identical cards, and a
failing schedule thousands (main account: 3,782 top-level runs, 2,161 of them a
schedule's failures). Chosen direction A (canvas "Runs — sketch"):

- **One line per piece of work**, day by day in the viewer's time zone:
  a list (batch), a conversation, a schedule's runs of the day; a run on its own
  is its own line. Open a line: its first runs and the way to the rest (the
  table, the conversation, every run of the schedule). Main account: today's
  135 runs → 15 lines; all of it 3,782 → about 1,379.
- **Needs you** above it: runs waiting for approval, active schedules with
  3+ failures in a row (`consecutive_failures`), from `GET /runs/attention`.
- `GET /runs/groups?tz=&before=&agent_id=&q=`: from the newest day with a run, 7
  days a page (`meta.next_before`). Measured on dev: 57 ms the first page, 11 ms
  the next; attention 8 ms.
- **Every run** (`?view=all`) is the list as before. A filter on a run's own
  details (status, source, model, time, schedule…) lists runs one by one; Compare
  switches to it. `GET /runs` takes `batch_id` and `session_id` (a line opened).
- The 3 rows tried before a list are separate runs today: they show as runs of
  their own.
