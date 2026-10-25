# Knowledge Bases — kế hoạch nâng cấp UI/UX

> 2026-10-24. Rà soát trên code, dữ liệu dev và trình duyệt (tài khoản demo; 1440px và 390px; axe WCAG 2.2 AA).
> Đồng bộ với các màn hình đã làm mới: MCP Servers, Custom Tools, Prompt Library.

## 0. Trả lời câu hỏi: đúng vậy

- **Phần truy hồi (backend) đã được nâng cấp xong:** RAG giai đoạn 1–4 (`docs/RAG_REPLACES_FINE_TUNING_PLAN.md`), cộng các bản sửa sau đó (`b5230d4`, tổ chức O4b).
  - pgvector thay Chroma;
  - hybrid tìm theo từ khoá + vector, gộp bằng RRF;
  - rerank, ngưỡng;
  - chunk theo cấu trúc, contextual retrieval;
  - tool `search_knowledge` / `read_document`, trích dẫn nguồn;
  - trace truy hồi, đánh giá hit@k trong Evals;
  - loader DOCX / HTML.
- **Giao diện thì gần như giữ nguyên từ trước.** Lần sửa frontend cuối là phần tổ chức (O4b) và gom modal xoá. Những gì backend làm được không hiện ra ở đâu cả, và trang vẫn dùng kiểu cũ (tab là nút, chữ 8px, không có trạng thái lỗi, không có hành động tiếp theo).
- **Tài liệu `docs/features/knowledge-bases.md` đã lỗi thời:** vẫn ghi ChromaDB, "vector search only", "no reranker", "no per-chunk source attribution". Cần viết lại cùng đợt này.

## 1. Hiện trạng đã kiểm

### 1.1 Lỗi và chỗ thiếu (có bằng chứng)

| # | Màn hình | Vấn đề | Bằng chứng | Mức |
|---|---|---|---|---|
| K1 | Trang KB | **Số tài liệu cũ:** tải lên xong, đầu trang vẫn ghi "1 doc" trong khi danh sách có 2 tài liệu. Tab Knowledge của agent ghi "2 docs" | Ảnh chụp sau khi tải lên. `useKBDocumentsQuery` ngừng poll khi tài liệu xong, nhưng không tải lại KB; worker tăng `total_documents` khi xử lý xong | Trung bình |
| K2 | Trang KB | **Xoá tài liệu bằng một cú bấm, không hỏi lại** — mất file và mất chunk, không hoàn tác được | `DocumentTable.vue:145` gọi xoá thẳng | Cao |
| K3 | Trang KB | **Tài liệu lỗi chỉ có thể xoá:** không có "Process again", không có "Replace". Trên dev: **40 tài liệu lỗi / 14 sẵn sàng**, 37 là "The uploaded file could not be found" | Truy vấn `kb_documents` | Cao |
| K4 | Danh sách | **Xoá KB đang có agent dùng:** liên kết với agent bị gỡ âm thầm (hộp xoá chỉ ghi chung "agent associations", không nêu agent nào, không báo người quản lý agent) | `delete_kb` xoá `agent_knowledge_bases` | Cao |
| K5 | Trang KB | **Không xem được KB chứa gì:** không xem được chunk của một tài liệu, không biết đã tạo ngữ cảnh (contextual) chưa, không biết model embedding | Không có endpoint, không có UI | Trung bình |
| K6 | Trang KB | **Không thử được việc truy hồi:** không biết một câu hỏi sẽ lấy đoạn nào, điểm bao nhiêu, vì sao không có gì (dưới ngưỡng) — dù `recall_kb` đã có trace | Không có UI | Cao (giá trị) |
| K7 | Trang KB | **Tải lên từng file một;** không có hàng đợi, không có tiến độ; lỗi chỉ hiện bằng toast | `DocumentUpload.vue` lấy `files[0]` | Trung bình |
| K8 | Trang KB | Không biết **agent nào đang dùng KB này**; không có nút xoá KB trên trang (chỉ có trên thẻ ở danh sách) | — | Trung bình |
| K9 | Danh sách | "**1 KB**" ở góc phải trông như dung lượng; huy hiệu "1 doc" chữ 8px, không đạt tương phản; nút sắp xếp không có nhãn | axe: `button-name` ×3, `color-contrast` ×3 | Trung bình |
| K10 | Mọi trang | Tab là nút (không phải tablist); nút chính thiếu tương phản; "1 chunks" sai ngữ pháp; "Ready" chữ 8px | axe trang KB / Settings / New | Thấp–TB |
| K11 | Agent → Knowledge | Câu chữ kỹ thuật ("RAG-powered context retrieval"); **nút gỡ (×) không có nhãn**; hộp "Assign KB" là `div` bấm được (không dùng được bằng bàn phím); không nói agent dùng KB thế nào (tự chèn ngữ cảnh khi đủ ngưỡng + tool `search_knowledge` + trích dẫn) | axe `button-name`; ảnh chụp | Trung bình |
| K12 | Tạo KB | Tạo xong mới tải lên được (hai bước tách rời); không gợi ý loại tài liệu nào phù hợp | Ảnh chụp | Thấp |

### 1.2 Đã kiểm và không phải lỗi

- **Bộ đếm tài liệu nhất quán ở backend:** chỉ tính tài liệu `ready`; xoá một tài liệu lỗi không làm giảm số. Chỉ có giao diện không nói số đó là "tài liệu sẵn sàng".
- **Hạn mức KB đã theo phạm vi** (tổ chức tính theo gói của tổ chức, `_limits_of`), không cần làm lại như B2.
- **Danh sách tài liệu đã poll khi đang xử lý** (5 giây), chỉ thiếu việc tải lại KB (K1).
- **390px không cuộn ngang** ở danh sách, tạo mới, trang KB.
- **Hộp "Assign KB" đạt axe;** chỉ là không dùng được bằng bàn phím (axe không bắt lỗi này).

## 2. Định hướng

1. **Cùng một "ngôn ngữ"** với MCP / Custom Tools / Prompt Library:
   - `.primary-aa`, `UTabs` có hash trong URL;
   - thẻ có dòng trạng thái và hành động tiếp theo;
   - đủ trạng thái rỗng / không khớp / đang tải / lỗi kèm "Try again";
   - chữ tối thiểu 12px;
   - xoá khi đang dùng → nêu tên agent và cho gỡ (như MCP Q9, Custom Tools Q6).
2. **Cho thấy chất lượng truy hồi.** Đây là thứ đã nâng cấp mà người dùng không nhìn thấy: thử một câu hỏi, xem đoạn nào được lấy và vì sao.
3. **Không mất dữ liệu bằng một cú bấm;** tài liệu lỗi có đường sửa.
4. **Nói đúng sự thật:** "N ready · M processing · K failed", không phải "N docs".

## 3. Thiết kế từng màn hình

### 3.1 Danh sách `/knowledge-bases`

```
┌ Knowledge Bases ─────────────────────────────────── [+ New knowledge base] ┐
│ Documents your agents read before answering — and cite. Searched by       │
│ meaning and by exact words; only passages that match well are used.       │
│ [🔍 Search]  [Sort ▾]  [All | Mine | Acme]                                 │
│ ┌─────────────────────────────┐ ┌─────────────────────────────┐          │
│ │ Notely help center          │ │ Pricing (2026)       ⚠      │          │
│ │ Yours · 12 ready            │ │ Acme · 8 ready · 2 failed   │          │
│ │ Used by 2 agents            │ │ Used by 0 agents            │          │
│ │ 1.9 MB · updated 3d ago     │ │ [Fix 2 documents →]         │          │
│ └─────────────────────────────┘ └─────────────────────────────┘          │
└───────────────────────────────────────────────────────────────────────────┘
```

- **Thẻ:**
  - tên;
  - của ai;
  - "N ready" (+ "M processing" / "K failed" nếu có);
  - "Used by N agents";
  - dung lượng và lần cập nhật;
  - nút **Fix K documents** khi có tài liệu lỗi; **Add documents** khi KB rỗng.
- **Lọc** All / Mine / Tổ chức (bỏ bộ lọc "With documents / Empty"); sắp xếp có nhãn.
- **Bỏ nút xoá trên thẻ** (chuyển vào Settings của trang KB).
- **Rỗng:** một câu giải thích + "New knowledge base" + gợi ý loại tài liệu hợp (FAQ, chính sách, tài liệu sản phẩm).

### 3.2 Tạo mới `/knowledge-bases/new` — một bước

- Tên + mô tả + của ai (Yours / Tổ chức — chỉ owner/admin), **và vùng thả file ngay trên trang**.
- Bấm **Create** thì tạo KB rồi tải các file đã chọn lên (hàng đợi, §3.4), xong chuyển sang trang KB.
- Gợi ý: "What works best: text documents with headings — help articles, policies, product docs. Scanned images aren't read."

### 3.3 Trang KB `/knowledge-bases/:id` — tab

```
┌ ← Knowledge Bases ──────────────────────────────────────────────────────┐
│ Notely help center            Yours · 12 ready · 1 failed · 2 agents    │
│ [ Documents (13) | Try a search | Agents (2) | Settings ]               │
├─────────────────────────────────────────────────────────────────────────┤
│ DOCUMENTS                                       [+ Add documents]       │
│ ┌ Drop files here (PDF, DOCX, HTML, TXT, CSV, MD · up to 10 MB each) ┐ │
│ │ refunds.md      ████████ Processing…                                │ │
│ │ pricing.pdf     ✓ Ready · 14 passages                               │ │
│ │ old.pdf         ✗ The file is gone — [Upload again] [Delete]        │ │
│ └─────────────────────────────────────────────────────────────────────┘ │
│ Name           Type   Size    Passages  Status   Added    ⋯             │
│ refunds.md     MD     91 B    1         Ready    now      [View][Delete]│
└─────────────────────────────────────────────────────────────────────────┘
```

- **Đầu trang:** tên + dòng tóm tắt (của ai · N ready · M processing · K failed · Used by N agents) + link quay lại có nhãn. **Sửa K1:** tải lại KB khi tài liệu xử lý xong.
- **Documents:**
  - **hàng đợi tải lên nhiều file:** từng file có trạng thái (đang gửi → đang xử lý → sẵn sàng / lỗi), kiểm loại và cỡ trước khi gửi;
  - **bảng** (thành thẻ ở 390px): tên, loại, cỡ, **passages** (thay chữ "chunks"), trạng thái bằng chữ, ngày thêm; tìm theo tên; lọc theo trạng thái;
  - **xoá có hỏi lại** (sửa K2); chọn nhiều để xoá;
  - **tài liệu lỗi:** lý do dễ hiểu (cùng một chỗ map thông báo) + hành động: **Process again** (khi file còn), **Upload again** (thay file, giữ chỗ), **Delete** (sửa K3); có nút "Fix all" khi nhiều tài liệu cùng lỗi;
  - **View** (ngăn kéo bên phải, sửa K5): thông tin tài liệu (model embedding, đã tạo ngữ cảnh hay chưa); danh sách passage có phân trang (số thứ tự, đoạn đầu, ngữ cảnh đã tạo nếu có); tìm trong tài liệu.
- **Try a search** (mới, sửa K6):
  - nhập một câu hỏi → kết quả **đúng như agent nhận được**: các passage được chọn (tài liệu, vị trí, điểm sau rerank, khớp theo từ hay theo nghĩa) và các passage bị loại vì dưới ngưỡng (thu gọn);
  - nếu không có gì: nói rõ "Nothing scored above the threshold — an agent would answer without this knowledge base";
  - không gọi LLM để trả lời — chỉ truy hồi (khác với Playground đã bỏ, Q3);
  - có link "Add as an eval case" sang Evals (retrieval case có sẵn).
- **Agents** (sửa K8): agent đang dùng KB (chỉ nêu tên agent người xem được dùng), mỗi agent có link; nút "Use in an agent" mở hộp chọn agent cùng phạm vi.
- **Settings:** tên, mô tả, của ai (+ "Make personal" như hiện nay); **vùng xoá nêu tên agent**, "Remove from N agents and delete" (sửa K4, Q2).
- **Thành viên (không quản lý):** chỉ đọc; vẫn dùng được Try a search (không lộ gì ngoài nội dung KB họ đã được dùng — Q4).

### 3.4 Hàng đợi tải lên (dùng chung cho Tạo mới và Documents)

- Chọn hoặc thả nhiều file; kiểm loại và cỡ từng file trên trình duyệt.
- Gửi tối đa 2 file một lúc (hạn mức tải lên phía server vẫn áp dụng; lỗi 429 thì chờ rồi thử lại).
- Mỗi dòng có tiến độ và lý do lỗi bằng lời dễ hiểu.
- Rời trang khi đang gửi thì hỏi lại.

### 3.5 Trong agent — tab Knowledge (sửa K11)

- **Đầu tab, giải thích bằng lời thường:** "Before answering, the agent looks in these knowledge bases and uses passages that match well. It can also search them again while it works, and cites what it used."
- **Danh sách KB gắn vào agent:** tên (link), "N ready", cảnh báo nếu có tài liệu lỗi hoặc KB rỗng; nút gỡ **có nhãn**.
- **Hộp chọn KB:** dùng nút / checkbox thật (dùng được bằng bàn phím), có tìm kiếm, chỉ KB cùng phạm vi, link "New knowledge base".
- **Liên quan:** link "Try a search" của từng KB; link sang Evals (retrieval cases).

### 3.6 Nơi khác có liên quan

| Nơi | Thay đổi |
|---|---|
| Trang run / chat — nguồn trích dẫn | Tên tài liệu là link mở **View** đúng passage trong KB (nếu người xem được dùng KB đó) |
| Gallery — cài agent mẫu có KB | Dùng cùng hàng đợi tải lên ở bước "add your documents" (kiểm khi làm) |
| Admin `/admin/knowledge-bases` | Hiển thị số tài liệu lỗi; giữ nguyên còn lại |
| `docs/features/knowledge-bases.md` | Viết lại cho đúng kiến trúc hiện tại |
| Developers (ví dụ API) | Cập nhật endpoint mới (search, chunks, reprocess) |

## 4. Backend cần thêm (nhỏ, dùng lại cái đã có)

| Endpoint | Ghi chú |
|---|---|
| `POST /knowledge-bases/{id}/search` | `{query, top_k?}` → các passage như `recall_kb` trả, kèm trace (điểm, khớp từ/nghĩa, có vượt ngưỡng không). Ai xem được KB thì dùng được; giới hạn 20 lần/phút; ghi chi phí embedding và rerank như một run |
| `GET /knowledge-bases/{id}/documents/{doc}/chunks?page=` | Phân trang 50; nội dung cắt ngắn; thêm `context` và `embedding_model` |
| `POST /knowledge-bases/{id}/documents/{doc}/reprocess` | Chỉ khi file còn; đưa về `pending` và xếp lại task; người quản lý |
| `PUT /knowledge-bases/{id}/documents/{doc}` (thay file) | Thay file giữ id; xoá chunk cũ khi chunk mới sẵn sàng |
| `GET /knowledge-bases/{id}/agents` | Agent dùng KB (lọc `accessible_agents`), số còn lại là "others" |
| `DELETE /knowledge-bases/{id}` | 409 `KB_IN_USE` kèm tên agent; `?detach=true` gỡ, lưu History, báo người quản lý (dùng `tools/usage.detach`-kiểu chung) |
| `KBOut` | Thêm `documents_processing`, `documents_failed`, `used_by` (một query gộp) |
| `KBDocumentOut` | Thêm `error_code` (máy đọc được) để giao diện map thành lời và hành động |

## 5. Câu chữ mẫu (UI tiếng Anh)

- **Rỗng:** "No knowledge bases yet. Add your help articles, policies or product docs — your agents read them before answering, and cite them."
- **Lỗi tài liệu:** "The file is gone — upload it again." / "We couldn't read this PDF — it may be a scan or damaged." / "Too long: over 500 pages."
- **Try a search, không có kết quả:** "Nothing matched well enough. An agent asked this would answer without this knowledge base."
- **Xoá khi đang dùng:** "2 agents use it (Support bot, Sales helper). Deleting it takes it out of them — kept in each agent's History."

## 6. Accessibility, responsive, hiệu năng

- axe WCAG 2.2 AA sạch ở mọi màn hình: nút icon có nhãn; chữ ≥ 12px; trạng thái có chữ; bảng có `scope`; tab dùng ARIA.
- Bàn phím: hộp chọn KB, hàng đợi tải lên, ngăn kéo View (giữ focus, Esc để đóng).
- 390px: bảng tài liệu thành thẻ; không cuộn ngang.
- **Hiệu năng:**
  - danh sách lấy số tài liệu theo trạng thái và `used_by` bằng một query gộp (`agent_knowledge_bases` đã có index `idx_agent_kb_kb`);
  - danh sách passage phân trang;
  - Try a search dùng lại cache embedding truy vấn.

## 7. Giai đoạn

| Giai đoạn | Nội dung | Nghiệm thu |
|---|---|---|
| **KB0 — sửa lỗi** (~0,5 ngày) | K1 tải lại KB khi tài liệu xong; K2 hỏi trước khi xoá; K4 409 / detach khi xoá KB đang dùng; nhãn nút (K9–K11); "passages" | Test Postgres cho 409 / detach; E2E: tải lên → số cập nhật; xoá phải xác nhận |
| **KB1 — backend mới** (~1,5 ngày) | `search`, `chunks`, `reprocess`, thay file, `agents`, số tài liệu theo trạng thái và `used_by`, `error_code` | Test Postgres + đột biến; phạm vi tổ chức (thành viên / người ngoài) |
| **KB2 — giao diện mới** (~2,5 ngày) | §3.1–3.5: danh sách, tạo một bước, trang KB có tab, hàng đợi tải lên, View, Try a search, tab Knowledge của agent | E2E: tạo + tải nhiều file → Try a search ra đúng passage → View → sửa tài liệu lỗi → gắn vào agent → xoá có detach; axe sạch; 390px |
| **KB3 — nơi liên quan + tài liệu** (~0,5 ngày) | Nguồn trích dẫn mở View; admin; viết lại `docs/features/knowledge-bases.md`; Developers | E2E: run có trích dẫn → mở đúng passage |

## 8. Kiểm thử

- **Backend:**
  - search trả đúng thứ tự và trace; dưới ngưỡng → rỗng;
  - phạm vi tổ chức (thành viên xem / người ngoài 404);
  - reprocess khi file còn / không còn;
  - thay file: chunk cũ còn tới khi chunk mới sẵn sàng;
  - 409 / detach;
  - số tài liệu theo trạng thái.
- **Đột biến:** khôi phục từ bản sao.
- **Frontend:** util (map lỗi → lời, hàng đợi) kiểm bằng bun.
- **E2E trên tài khoản demo** (thao tác thật trên UI), axe, 390px, chế độ tối.
- **Hồi quy:** chat có KB vẫn trích dẫn; Evals retrieval vẫn chạy; Gallery cài agent có KB.

## 9. Cần bạn quyết định

> **2026-10-24: bạn đồng ý cả Q1–Q6 theo đề xuất; triển khai KB0 → KB3.**

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q1 | Gộp "Tạo KB" và "Tải tài liệu" thành **một bước**? | Có |
| Q2 | Xoá KB đang có agent dùng: **409 + nêu tên agent + "gỡ rồi xoá"** (như MCP, Custom Tools)? | Có |
| Q3 | Thêm **Try a search** (chỉ truy hồi, không gọi LLM để trả lời) — không phải Playground đã bỏ? | Có |
| Q4 | Thành viên (không quản lý) của tổ chức **dùng được Try a search** trên KB của tổ chức? | Có (họ đã dùng nội dung đó qua agent) |
| Q5 | **Thay file** giữ nguyên id tài liệu (trích dẫn cũ vẫn trỏ đúng tài liệu)? | Có |
| Q6 | Dọn **37 tài liệu lỗi "file not found"** trên dev (dữ liệu thử cũ)? | Không tự xoá — giao diện mới cho "Upload again / Delete"; bạn tự dọn |

## 10. Tiến độ

### KB0 — xong (2026-10-24)

**Đã sửa:**
- **K1:** truy vấn tài liệu theo dõi số tài liệu đang xử lý; khi một tài liệu xử lý xong, tải lại KB, danh sách và KB của agent (trừ chính truy vấn tài liệu).
- **K2:** xoá tài liệu phải xác nhận, hộp nêu tên file; nút có nhãn "Delete <file>"; "passage(s)" thay cho "chunks".
- **K4 (Q2):** `DELETE /knowledge-bases/{id}`:
  - agent còn hoạt động đang dùng KB → 409 `KB_IN_USE`, kèm số agent và tên các agent người xoá được dùng;
  - `?detach=true` gỡ KB khỏi agent và báo người quản lý từng agent (`kb_removed`), trừ người xoá;
  - agent đã xoá không tính.
  - Giao diện: lần bấm đầu nhận 409 thì hộp đổi thành "1 agent uses it (…)" + nút "Take it off 1 agent and delete".
  - Liên kết KB–agent không nằm trong History của agent, nên câu chữ chỉ nói "managers are told".
- **K11 (một phần):** nút gỡ KB trong tab Knowledge có nhãn; hộp "Assign KB" dùng `button` thật (dùng được bằng bàn phím, nội dung hợp lệ trong button). Phần còn lại của tab làm ở KB2.

**Kiểm thử:**
- `tests/test_kb_ui_pg.py`: 3 test.
- Toàn bộ backend: **1660 qua**.
- Đột biến **4/4** bị bắt.
- **E2E** (tài khoản demo):
  - tạo KB, tải file → đầu trang tự lên "1 doc" không cần tải lại trang;
  - xoá tài liệu → hộp hỏi lại, bấm Cancel thì tài liệu còn;
  - gắn KB vào agent bằng hộp mới;
  - xoá KB ở danh sách → "1 agent uses it (PL4b Agent …)" → gỡ và xoá; liên kết = 0.
- Các mục axe còn lại trên trang agent (nhãn "Knowledge" ở sidebar, tỉ lệ thành công màu xanh, link quay lại) thuộc khung trang agent, có từ trước.

### KB1 — xong (2026-10-25)

**Backend mới** (`backend/app/api/v1/knowledge_bases.py`):
- **Danh sách, trang KB, sửa KB** trả thêm `documents_processing`, `documents_failed`, `used_by`:
  - hai truy vấn gộp cho cả trang (`_counts`);
  - `total_documents` vẫn chỉ đếm tài liệu sẵn sàng;
  - agent đã xoá không tính.
- **`GET /{id}/agents`:** các agent dùng KB. Chỉ nêu tên agent bạn được dùng; số còn lại trả về trong `others`.
- **`POST /{id}/search`** (Try a search, Q3/Q4):
  - chạy đúng đường tìm kiếm của agent: hybrid, rerank, ngưỡng liên quan;
  - trả `results`, `left_out` (tối đa 10 đoạn bị ngưỡng loại, tốt nhất trước), `candidates`, `rerank`, `latency_ms`;
  - không viết câu trả lời;
  - ai thấy KB đều thử được, kể cả thành viên;
  - giới hạn 20 lần/phút (`kb_search_rate_limit`);
  - embedding lỗi → 503 `SEARCH_UNAVAILABLE`, không lộ chi tiết lỗi.
- **`GET /{id}/documents/{doc}/chunks`:**
  - passage theo thứ tự (offset, limit ≤ 100);
  - lọc theo chữ `q` (ký tự LIKE được escape);
  - mỗi passage kèm context đã viết cho nó;
  - kèm model embedding và số passage có context.
- **`POST /{id}/documents/{doc}/reprocess`:**
  - chỉ người quản lý KB được gọi;
  - file đã mất → 409 `FILE_MISSING` (đường dẫn kiểm bằng `resolve_path`, không ra khỏi thư mục uploads);
  - đang xử lý → 409 `DOCUMENT_BUSY`;
  - tài liệu đang sẵn sàng thì bị trừ khỏi tổng, worker cộng lại khi xong.
- **`PUT /{id}/documents/{doc}`** (thay file, Q5):
  - giữ nguyên id, nên các nguồn đã trích dẫn vẫn trỏ đúng;
  - passage cũ vẫn tìm được cho tới khi passage mới sẵn sàng;
  - hạn mức dung lượng trừ file cũ trước khi kiểm;
  - không giữ khoá dòng trong lúc nhận file, kiểm lại dưới khoá sau đó;
  - file cũ bị xoá sau khi commit.
- **`KBDocumentOut`** có thêm:
  - `error_code`: `file_missing` / `temporary` / `too_long` / `unreadable` / `no_text` / `encoding` / `failed`, để giao diện chọn hành động;
  - `status_at`;
  - `stuck`.

**Sửa thêm (tìm ra khi review):**
- **Tài liệu kẹt.** Worker bị giết (giới hạn 30 phút, hoặc crash) để tài liệu ở `processing` mãi mãi. Khi đó Process again và Replace luôn bị từ chối, và không có gì dọn.
  - Thêm cột `kb_documents.status_at` (migration mới `kb1s2t3a4t5s`, nullable).
  - Tài liệu đang chờ hoặc đang xử lý quá 35 phút thì `stuck = true` và được xử lý lại.
- **Đếm hai lần.** Worker cộng `+1` vô điều kiện.
  - Bây giờ worker khoá dòng khi bắt đầu.
  - Một lần giao lại cho tài liệu đã xong (`ready`/`error`) thì bỏ qua.
  - Chỉ bước chuyển `processing` → `ready`/`error` mới được tính. Lần chạy thua cuộc thì rollback, không đếm và không ghi đè passage.
- **Tài liệu lỗi không còn passage**, kể cả tài liệu đang được thay file mà file mới lỗi.
- **`recall_kb(..., rejected=[])`** thu lại các ứng viên bị loại để hiển thị.

**Kiểm thử:**
- `tests/test_kb_ui_pg.py`: 19 test.
- `tests/test_kb_hybrid_pg.py`: thêm 2 test (`rejected`).
- Toàn bộ backend: **1677 qua**.
- Đột biến **31/31** bị bắt. Lần đầu sống 2 (agent đã xoá vẫn được đếm; path traversal), đã thêm test cho cả hai.
- **Chạy thật** (dev, tài khoản demo, embedding Gemini và reranker thật):
  - số đếm và agent đúng;
  - tìm kiếm: rerank `ok`, câu lạc đề trả 0 đoạn;
  - xem passage;
  - Process again: chạy lại khi đang bận → 409, sau đó sẵn sàng, tổng vẫn 1;
  - Replace: cùng id, sẵn sàng, tổng vẫn 1, tìm được nội dung mới.

### KB2 — xong (2026-10-25)

**Giao diện mới** (`frontend/app`):
- **Danh sách** (`pages/knowledge-bases/index.vue`, `components/kb/Card.vue`):
  - mỗi thẻ có: của ai · "N ready · M processing · K failed" · "Used by N agents" · dung lượng · lần sửa;
  - nút **Fix K documents** (mở trang KB, lọc sẵn tài liệu lỗi) hoặc **Add documents** khi KB rỗng;
  - tìm, sắp xếp có nhãn, lọc All / Mine / tổ chức;
  - bỏ nút xoá trên thẻ (chuyển vào Settings);
  - đủ trạng thái rỗng / không khớp / đang tải / lỗi.
- **Tạo mới một bước** (Q1): tên, mô tả, của ai và vùng thả file trên cùng một trang. Nút "Create and add N files" tạo KB, gửi file, rồi mở trang KB.
- **Hàng đợi tải lên** (`composables/useKbUploadQueue.ts`, `components/kb/UploadQueue.vue`):
  - nhiều file, gửi 2 file một lúc;
  - kiểm loại, cỡ và file rỗng trước khi gửi;
  - mỗi dòng theo tài liệu nó trở thành (đang xử lý → sẵn sàng, N passages / lỗi bằng lời);
  - 429 ngắn (≤ 60 giây) thì chờ rồi thử lại; dài hơn thì báo ngay "try again in N minutes";
  - rời trang khi đang gửi thì hỏi lại.
- **Trang KB** có tab trong URL: Documents / Try a search / Agents / Settings. Ở 390px hàng tab cuộn ngang trong chính nó.
  - Đầu trang: của ai · số tài liệu theo trạng thái · số agent · dung lượng.
  - Thành viên (không quản lý) thấy "View only" nhưng vẫn Try a search được (Q4).
- **Documents** (`components/kb/DocumentTable.vue`, `DocumentActions.vue`):
  - bảng có `scope`, ở màn hẹp thành thẻ;
  - tìm theo tên; lọc trạng thái (link "Fix" mở sẵn bộ lọc lỗi);
  - chọn nhiều để xoá;
  - tài liệu lỗi hoặc kẹt: lý do bằng lời (`utils/kb.ts` map `error_code`) và hành động đúng: **Process again** / **Upload again** (giữ id, Q5) / Delete;
  - "Process N again" khi có nhiều tài liệu lỗi;
  - tài liệu sẵn sàng: **View** và **Replace**.
- **View** (`components/kb/DocumentDrawer.vue`):
  - ngăn kéo bên phải, Esc để đóng;
  - số passage có context; model embedding;
  - passage theo trang (20), có context thu gọn, tìm trong tài liệu;
  - mở từ một kết quả tìm kiếm thì nhảy đúng trang và đánh dấu passage đó (dùng lại cho trích dẫn ở KB3).
- **Try a search** (`components/kb/TrySearch.vue`, Q3):
  - câu hỏi + số passage;
  - các passage agent sẽ nhận: tài liệu · vị trí · độ liên quan · khớp theo từ hay theo nghĩa, bấm để mở View;
  - "Left out" thu gọn;
  - không có gì thì nói rõ "An agent asked this would answer without this knowledge base";
  - gợi ý đưa câu hỏi vào Evals ("Retrieves source") của agent đang dùng KB.
- **Agents** (`components/kb/AgentsPanel.vue`): agent đang dùng (chỉ tên agent bạn được dùng, còn lại là số); "Use in an agent" chọn trong các agent cùng phạm vi mà bạn quản lý.
- **Settings:** của ai + Make personal; tên và mô tả; vùng xoá nêu tên agent → "Take it off N agents and delete".
- **Tab Knowledge của agent** (`components/agent/KnowledgeTab.vue`):
  - câu giải thích bằng lời thường;
  - mỗi KB: số tài liệu theo trạng thái, cảnh báo khi KB rỗng / có tài liệu lỗi / khác phạm vi, link "Try a search";
  - hộp chọn có tìm kiếm, dùng nút thật.
  - Mô tả tab trong trang agent cũng bỏ chữ "RAG-powered".

**Backend thêm:**
- `GET /agents/{id}/knowledge-bases` trả kèm số tài liệu theo trạng thái và `used_by`.
- CORS cho trang đọc `Retry-After` (`expose_headers`). Trước đó trình duyệt ẩn header này: mọi lần thử lại sau 429, kể cả làm mới phiên đăng nhập trong `useApi`, đều phải đoán thời gian chờ.

**Tìm ra khi E2E:**
- **Giới hạn tải lên 20 file/giờ/người dùng** (`kb_upload_rate_limit`, tính cả Process again và Replace) chạm rất nhanh khi tải nhiều file. Giao diện giờ báo rõ thời gian chờ. Có nâng giới hạn hay không là việc bạn quyết (§11).
- **Reranker chấm 0** câu "How long do refunds take?" với đoạn "Orders can be refunded within 30 days": đoạn này nói về thời hạn được hoàn tiền, không phải hoàn tiền mất bao lâu. Đây là phán đoán của reranker, không phải lỗi; Try a search được làm ra chính để thấy những chỗ như vậy.
- **Không phải lỗi:** component mới không hiện ở dev là do Vite giữ bản biên dịch cũ của file dùng nó. Bản build sạch không gặp.

**Kiểm thử:**
- `utils/kb.ts`: 13 test bun (map lỗi, trạng thái, số đếm, kiểm file, 429).
- Backend:
  - `test_kb_ui_pg.py` 20 test;
  - thêm test CORS `Retry-After`;
  - đột biến 2/2 bị bắt;
  - toàn bộ backend: **1679 qua**.
- Typecheck 0 lỗi; eslint sạch.
- **E2E trên trình duyệt, tài khoản demo, thao tác thật:**
  - danh sách;
  - Tạo mới với 3 file tốt/hỏng + 1 `.exe` bị chặn trước khi gửi → "2 ready · 1 failed";
  - Try a search ra đúng passage (relevance 80–100%), câu lạc đề → "Nothing matched";
  - mở passage → View, đánh dấu đúng passage, Esc đóng; tìm trong tài liệu;
  - Upload again tài liệu lỗi → cùng id, "3 ready";
  - Use in an agent → tab Knowledge của agent hiện KB;
  - xoá nêu tên agent → gỡ và xoá, còn 0 liên kết;
  - 429: "try again in 34 minutes" ngay lập tức.
  - axe sạch ở mọi màn hình (sáng và tối), 390px không cuộn ngang, không có lỗi JS.

### KB3 — xong (2026-10-25)

- **Nguồn trích dẫn mở đúng passage:**
  - mỗi source của run giờ có thêm `chunk_index` (`core/citations.public_view`); widget, A2A và MCP vẫn lọc riêng, không lộ field này;
  - badge nguồn trong chat và thẻ Sources ở trang run là link tới `/knowledge-bases/{kb}?doc=…&at=…`;
  - trang KB mở View đúng trang và đánh dấu "the one cited";
  - run cũ chưa có `chunk_index` thì mở tài liệu ở trang đầu;
  - tài liệu đã xoá hoặc chưa sẵn sàng thì báo bằng lời.
- **Admin `/admin/knowledge-bases`:** cột Documents ghi "N ready · M processing" và huy hiệu "K failed"; trang chi tiết cũng vậy (dùng chung `_counts`). Thêm nhãn cho nút xem và hai ô chọn.
- **Gallery:** khi cài agent mẫu cần KB, mỗi lựa chọn ghi số tài liệu sẵn sàng; link "create one" mở trang tạo mới. Gallery không tải file lên nên không cần hàng đợi.
- **Developers:**
  - ví dụ API cho list (kèm số đếm), upload, documents (`error_code`, `stuck`), search, chunks, reprocess, replace, agents, delete (`?detach=true`) — shape lấy từ API thật;
  - nhãn method đủ tương phản.
- **`docs/features/knowledge-bases.md` viết lại:** pgvector, chunk theo cấu trúc, contextual retrieval, hybrid + RRF + rerank + ngưỡng, tool, trích dẫn, phạm vi, sửa tài liệu lỗi, màn hình, API, giới hạn.
- **Chi phí của Try a search:** giống run, embedding và rerank do nền tảng trả; được đếm trong metric `rag_helper_tokens_total`; giới hạn 20 lần/phút. (Trong run, các chi phí này cũng không tính vào người dùng — `core/rag_usage.py`.)
- **Contrast:** `.citation` và badge nguồn trong chat dùng sắc đậm hơn (đạt AA).

**Kiểm thử:**
- Backend:
  - thêm test admin (đếm) và test `public_view` (`chunk_index`, khách của widget không thấy);
  - toàn bộ: **1680 qua**;
  - đột biến 3/3 bị bắt.
- `utils/kb.ts`: 16 test bun (thêm `sourceLink`).
- Typecheck 0 lỗi.
- **E2E (tài khoản demo, chat thật với "Support Reply Drafter"):**
  - câu trả lời trích `[S1]` → bấm badge → trang KB mở View, "Passage 3 · the one cited";
  - thẻ Sources ở trang run → cùng kết quả;
  - run cũ → mở tài liệu;
  - id tài liệu không còn → báo, xoá query;
  - Developers có đủ endpoint mới;
  - admin: 12 KB có tài liệu lỗi ở trang 1, khớp DB.
  - axe sạch: View, Sources, Developers, admin (sáng và tối).
  - Các mục axe còn lại trên trang chat thuộc khung chat (danh sách hội thoại, nút "View run", tab), có từ trước và ngoài phạm vi KB.

## 11. Cần bạn quyết định thêm

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q7 | Giới hạn tải lên hiện là **20 file/giờ/người dùng** (tính cả Process again và Replace). Có nâng không? | **2026-10-25, bạn đồng ý:** tách làm hai giới hạn theo gói (xem bên dưới). |

### Q7 — đã làm (2026-10-25)

- **Vì sao tách:** chi phí thật nằm ở việc xử lý: mỗi passage một lần gọi model phụ (viết context) và một lần embedding, nền tảng trả. File mới đã bị hạn mức dung lượng chặn; Process again và Replace thì không, nên giữ chặt hơn.
- **Hai giới hạn mỗi giờ, cho mỗi người, theo gói của phạm vi KB:**

  | Gói | File mới | Xử lý lại (Process again + Replace) |
  |---|---|---|
  | Free | 20 | 10 |
  | Pro | 100 | 30 |
  | Business | 300 | 60 |

  - KB của tổ chức tính theo gói của tổ chức; bộ đếm tách theo phạm vi (`rl:kb_uploads:{người}:{tổ chức | personal}`).
  - Lần bị từ chối vì lý do khác (đang xử lý, mất file) không bị tính.
  - Quá giới hạn: `429` + `Retry-After`; giao diện báo "Upload / Processing limit reached — try again in N minutes".
- **Mã:** `KB_TIER_LIMITS` (`uploads_per_hour`, `reprocessing_per_hour`), `_processing_limit` trong `api/v1/knowledge_bases.py`; bỏ `kb_upload_rate_limit`.
- **Trang giá:** bảng so sánh thêm dòng "Documents added / processed again per hour"; `test_pricing_sync` kiểm số khớp backend.
- **Kiểm thử:** 4 test Postgres (giới hạn theo gói, KB của tổ chức, lần bị từ chối không tính, quá giới hạn thì không gửi và không đổi gì); đột biến 9/9 bị bắt.
- **Về lâu dài:** đếm theo số passage xử lý mỗi ngày thay vì số file (một file 1 trang và 50 trang hiện tính như nhau).


### Hạn mức theo số đoạn mỗi ngày — đã làm (2026-10-25)

> Bạn chọn **2.000 / 20.000 / 100.000** đoạn mỗi ngày (Free / Pro / Business).

- **Đếm theo phạm vi KB:** KB tổ chức dùng gói của tổ chức, KB cá nhân dùng gói của chủ KB; mỗi ngày tính theo giờ UTC (`core/kb_meter.py`).
- **Worker:** sau khi chia đoạn thì giữ chỗ một cách nguyên tử (Lua trên Redis). Tài liệu không vừa thì không được xử lý và không bị trừ: `error_code: daily_limit`, "process it again tomorrow".
- **Khi gửi:** tải lên, Process again, Replace khi hạn mức hôm nay đã hết → `429 KB_DAILY_LIMIT`, `Retry-After` tới nửa đêm UTC; giới hạn theo giờ không bị dùng.
- **Ngoại lệ:** Redis lỗi thì không chặn (có ghi log); `reindex_rag` (nhúng lại khi đổi model) không tính.
- **Giao diện:** hàng đợi và bảng tài liệu hiện đúng lời của server; tài liệu `daily_limit` có nút "Process again"; trang giá có dòng "Knowledge passages processed per day" (`test_pricing_sync` kiểm).
- **Kiểm thử:** 3 test Postgres (hết hạn mức thì từ chối và giữ nguyên; KB tổ chức theo gói tổ chức; tài liệu không vừa thì không xử lý, không trừ, rồi qua được khi còn chỗ), 3 test `kb_meter`; Lua chạy đúng trên Redis dev (3 → từ chối 3 → nhận 2, TTL 2 ngày).
