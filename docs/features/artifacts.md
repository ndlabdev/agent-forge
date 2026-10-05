# Artifacts / Generative UI — phân tích & thiết kế

> Trạng thái: **Đã triển khai** · 2026-10-05 · Kiểm thử: [artifacts-test-cases.md](artifacts-test-cases.md) · Thuộc [NEXT_GEN_FEATURES](../NEXT_GEN_FEATURES.md) #6

## 1. Mục tiêu

Agent trả về **nội dung trực quan có cấu trúc** — biểu đồ, bảng, sơ đồ, tài liệu, trang HTML tương tác — hiển thị ngay
trong chat và trang run, xem dữ liệu gốc, tải về, sửa bằng cách nhắn agent ("đổi sang biểu đồ cột"). Hai điều kiện
không thương lượng: **không thể gây hại cho người xem** (bảo mật) và **không được bịa số liệu** (độ chính xác).

## 2. Các hệ thống tham chiếu

| Hệ thống | Điểm học được |
|---|---|
| Claude Artifacts | nội dung chạy trong iframe trên **domain riêng** (khác app), có phiên bản, sửa qua hội thoại |
| ChatGPT Canvas / Gemini Canvas | tài liệu / code sửa tại chỗ, "Preview" mới chạy HTML |
| **MCP Apps** (SEP-1865 — Claude, ChatGPT, Cursor, VS Code đã hỗ trợ) | **chuẩn bảo mật** cho UI do server sinh: iframe sandbox; CSP mặc định `default-src 'none'; connect-src 'none'; img-src 'self' data:`; không được nới domain chưa khai; giao tiếp chỉ qua `postMessage` được kiểm; khung UI phải phân biệt rõ; giới hạn tài nguyên |

## 3. Hiện trạng đo được

| Có sẵn | Ghi chú |
|---|---|
| Markdown của LLM qua **DOMPurify allowlist** (cấm `script/iframe/svg/style`, `on*`) | giữ nguyên cho văn bản |
| `nuxt-charts` (vue-chrts → unovis) | tooltip render bằng `toDisplayString` (Vue escape) — đã kiểm tra mã: **không** có `v-html` |
| `file_create` (txt/md/csv), `code_execute` (Python/JS, subprocess có giới hạn) | `code_execute` là nơi **tính** số liệu chính xác |
| Sources `[S#]`, research `evidence`, kết quả tool trong `run.steps` | là "kho bằng chứng" để kiểm số liệu |
| Frontend **chưa có CSP**; API có `default-src 'none'; frame-ancestors 'none'` | HTML do AI sinh **không được** chạy trong trang chính |

## 4. Mô hình đe doạ (threat model)

Nội dung artifact do **LLM** sinh, mà LLM có thể bị **prompt injection** (trang web Deep Research đọc, tài liệu KB, tin
nhắn người gọi MCP/A2A). Coi artifact là **không tin cậy**:

| Mối đe doạ | Ví dụ |
|---|---|
| XSS trong trang chính | nhãn biểu đồ `<img src=x onerror=…>`, sơ đồ Mermaid khai thác lỗi renderer (Mermaid từng có CVE XSS) |
| Đánh cắp phiên / dữ liệu | HTML đọc cookie, `localStorage`, gọi API AgentForge bằng phiên người dùng, đọc DOM trang cha |
| Rò rỉ dữ liệu ra ngoài | `fetch`/ảnh/CSS tới máy chủ kẻ tấn công kèm dữ liệu hội thoại nhúng trong artifact |
| Lừa đảo (phishing) | HTML giả form "đăng nhập lại", điều hướng khung sang trang giả mạo (`location=`, `<meta refresh>`), mở popup |
| Tiêu tốn tài nguyên | vòng lặp vô hạn, DOM khổng lồ làm treo tab |
| **Số liệu sai** | LLM chép nhầm / làm tròn sai / bịa số khi vẽ biểu đồ — người đọc tin hình hơn chữ |

## 5. Thiết kế

### 5.1 Hai lớp hiển thị theo mức rủi ro

| Loại | Dữ liệu | Hiển thị | Lý do |
|---|---|---|---|
| **chart** (bar, line, area, donut) | JSON có schema (nhãn + số) | component Vue gốc | **không có mã thực thi** — chỉ dữ liệu; nhãn là văn bản thuần |
| **table** | cột (kiểu: text, number, percent, currency, date) + hàng | component Vue gốc | như trên |
| **document** | Markdown | renderer markdown hiện có (DOMPurify) | đã được kiểm |
| **diagram** | mã Mermaid | **iframe sandbox** | renderer phức tạp, lịch sử CVE → cô lập dù đã `securityLevel: strict` |
| **html** | tài liệu HTML/JS | **iframe sandbox, bấm "Chạy" mới chạy** | mã tuỳ ý → cô lập tối đa |

### 5.2 Sandbox (theo MCP Apps)

- `<iframe sandbox="allow-scripts" src="/af-sandbox">` (loader có CSP riêng, nhận nội dung qua `postMessage` — không
  dùng `srcdoc` vì `srcdoc` thừa kế CSP của trang app, xem [frontend-csp.md](frontend-csp.md)) — **không** `allow-same-origin` → origin mờ (opaque): không đọc được
  cookie / `localStorage` / DOM trang cha; request tới API AgentForge bị CORS chặn và không mang cookie. **Không**
  `allow-forms`, `allow-popups`, `allow-top-navigation`, `allow-modals`, `allow-downloads`.
- **CSP chèn đầu tài liệu** (nhiều chính sách = giao nhau → nội dung chỉ thắt chặt thêm được):
  `default-src 'none'; script-src 'unsafe-inline' <origin>/vendor/; style-src 'unsafe-inline'; img-src data: blob:;
  font-src data:; connect-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'`
  → **không một byte nào ra mạng** (fetch, ảnh, font, CSS ngoài đều bị chặn).
- Server **loại bỏ** `<meta http-equiv>`, `<base>` khỏi HTML. CSP trong khung **không** chặn được khung tự điều hướng
  (`location=…` — kênh rò rỉ dữ liệu qua URL) → trang app đặt `frame-src 'self'` (meta trong app shell): khung chỉ
  điều hướng được về origin của app; trang cha **canh sự kiện `load`**: lần tải thứ hai → xoá khung, báo đã chặn.
- `postMessage`: trang cha chỉ nhận tin từ đúng `contentWindow` của khung, đúng dạng `{type: "af-artifact", …}`
  (chiều cao, SVG để tải về); chiều cao bị kẹp.
- HTML **không tự chạy**: khung chỉ tạo khi bấm *Chạy preview*; nút *Dừng* huỷ khung (treo / tốn CPU). Viền + nhãn
  "Nội dung do agent tạo · chạy cô lập, không có mạng" để người xem không nhầm với giao diện AgentForge.
- Thư viện cho sandbox (Mermaid) **tự host** từ `node_modules` qua `/vendor/mermaid/` (không CDN — tránh chuỗi cung ứng).
- Giới hạn: HTML ≤ 200 KB, Mermaid ≤ 20 KB, bảng ≤ 500 hàng × 20 cột, biểu đồ ≤ 10 series × 200 điểm.

### 5.3 Độ chính xác dữ liệu

1. **Schema chặt**: số phải hữu hạn; số điểm khớp số nhãn; donut không âm; bắt buộc tiêu đề, nhãn trục, đơn vị
   khi có số; nhãn không chứa HTML. Sai → tool trả lỗi để agent sửa (không lưu artifact hỏng).
2. **Kiểm nguồn gốc số liệu (data check)** — xác định, không tốn LLM: mọi số trong chart/table được đối chiếu với
   **kho bằng chứng của chính run**: đề bài + lịch sử hội thoại, kết quả mọi tool (search, scrape, KB, `code_execute`,
   `database_query`…), đoạn trích nguồn `[S#]`, ghi chú research. So khớp có chuẩn hoá (`1,234.5` = `1234.5` =
   `1.234,5`; `%`; cho phép làm tròn đúng số chữ số hiển thị). Kết quả lưu cùng artifact và **hiện cho người xem**:
   ✅ "12/12 giá trị có trong nguồn" · ⚠️ "3 giá trị không tìm thấy trong nguồn của run này" (liệt kê).
3. **Khuyến khích tính bằng code**: mô tả tool hướng agent dùng `code_execute` cho số dẫn xuất (tổng, trung bình, %)
   — kết quả code nằm trong kho bằng chứng nên số được kiểm khớp. **Taint theo lời gọi**: kết quả của tool tính toán
   (`code_execute`, `calculator`, `json_transform`, `regex_tool`) chỉ được tính khi mọi số không phải hằng (≤ 12, 24,
   60, 100, 365, 1000…) trong **đầu vào** đã có trong bằng chứng — chặn việc agent gõ số tự nhớ vào code rồi in ra
   (phát hiện khi E2E). Đầu vào của tool không bao giờ là bằng chứng; kết quả tool tìm kiếm / đọc luôn là bằng chứng.
4. **Minh bạch**: mọi chart có "Xem dữ liệu" (bảng) + tải CSV; nguồn `[S#]` gắn ở chú thích, kiểm tồn tại.
5. **Cảnh báo ngữ nghĩa**: donut khai là % mà tổng ≠ 100 (±1); trục thời gian không tăng dần; giá trị thiếu.

### 5.4 Tạo, sửa, phiên bản

- Tool **`create_artifact`** (`type`, `title`, nội dung theo loại, `sources`) và **`update_artifact`** (`artifact_id`
  → phiên bản mới, giữ lịch sử). Bật như tool khác cho agent.
- Lịch sử chat liệt kê artifact của các lượt trước (`[Already shown with this answer: …]` — id, loại, tiêu đề) →
  "đổi sang biểu đồ cột" sửa đúng artifact; engine xoá ghi chú này nếu model chép vào câu trả lời.
- `update_artifact` **giữ nguyên loại**: id sai / đổi loại → lỗi rõ ràng thay vì ghi đè artifact khác (lỗi E2E).
- Kiểm số khi sửa ở lượt sau: bằng chứng gồm task + tool call của các lượt trước trong cùng chat và các số đã được
  kiểm của phiên bản trước.
- Bảng `artifacts` (id, root_id, version, run_id, user_id, agent_id, type, title, spec, data_check, sources); API theo
  chủ sở hữu: liệt kê theo run, xem, các phiên bản, tải về.
- Tải về: chart → SVG + CSV; table → CSV; diagram → SVG + `.mmd`; document → `.md`; html → `.html`.

## 6. Kế hoạch

| Bước | Nội dung | Kiểm thử |
|---|---|---|
| 1 | model + migration; validate theo loại; data check; tool create / update; liên kết run, lịch sử chat; API | unit: schema, kiểm số (chuẩn hoá, làm tròn, % , dẫn xuất), quyền sở hữu, giới hạn |
| 2 | frontend: card theo loại, xem dữ liệu, tải về, badge kiểm số; sandbox (diagram, html) + canh điều hướng | Playwright: render từng loại; **tấn công thật** (XSS nhãn, HTML đọc cookie / storage / DOM cha, fetch, ảnh ngoài, meta refresh, `location=`, form, popup) → tất cả bị chặn |
| 3 | E2E với LLM thật: agent vẽ chart từ `code_execute`, bảng từ nguồn, sơ đồ, HTML; sửa qua chat | dữ liệu khớp, data check đúng |

**Phát hiện thêm khi triển khai:** `renderMarkdown` dùng `USE_PROFILES: {html: true}` — option này **thay**
`ALLOWED_TAGS`, nên allowlist chưa từng có hiệu lực (video / audio / input lọt qua) → đã sửa cho toàn app. Thư viện
biểu đồ (unovis) dựng nhãn trục bằng chuỗi SVG giữ thuộc tính → nhãn được bỏ `<>` ở cả server lẫn client. Trục giá
trị bắt đầu từ 0, đường thẳng giữa các điểm đo (không làm phóng đại / bịa giá trị trung gian).

**Chưa làm:** gửi artifact qua MCP Apps cho Claude / ChatGPT; artifact gọi được LLM / API; chỉnh sửa trực tiếp kiểu
Canvas; CSP cho toàn frontend (nên làm riêng — tăng an toàn chung).
