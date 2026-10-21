# Prompt Library — kế hoạch cải tiến (chức năng + UI/UX)

> Created: 2026-10-21 · Bản 2 (chi tiết, kèm thiết kế UI/UX) · Trạng thái: **PL0–PL4 đã xong** (2026-10-21) — Q1–Q9 đã chốt (đồng ý hết); tiến độ ở §16. PL5 chờ bạn quyết.
>
> Ký hiệu bằng chứng: **[code]** đọc trong code · **[dữ liệu]** DB dev · **[UI]** thử và chụp màn hình trên trình duyệt (tài khoản demo, 1440px và 390px, axe) · **[nguồn]** tài liệu bên ngoài (§15).

## Mục lục

0. Tóm tắt
1. Prompt Library để làm gì — người dùng và việc họ cần làm
2. Hiện trạng (code, dữ liệu)
3. Vấn đề chức năng (P1–P12)
4. Rà soát UI/UX hiện tại (U1–U14)
5. Bài học từ thị trường
6. Định hướng và nguyên tắc
7. Thiết kế chức năng
8. Thiết kế UI/UX — từng màn hình
9. Dữ liệu, API, migration
10. An toàn
11. Giai đoạn, việc theo file, tiêu chí nghiệm thu
12. Kiểm thử
13. Cần bạn quyết định
14. Rủi ro, triển khai, đo lường
15. Nguồn

---

## 0. Tóm tắt

**Prompt Library là nơi viết hướng dẫn cho agent một lần, rồi dùng cho nhiều agent.**

**Phần nền đã chắc:**
- phiên bản không sửa được;
- render an toàn (không có template engine, thay biến một lượt);
- phân quyền cá nhân / tổ chức;
- cache khi chạy.

**Nhưng gần như không ai dùng:** DB dev có 13 prompt và **0 agent liên kết** [dữ liệu].

**Nguyên nhân tìm được** (đều đã kiểm):
1. **Liên kết là đặt cược mù.**
   - Sửa prompt thì **mọi agent đổi theo ngay**; không có bản nháp, không test, không biết ảnh hưởng ai (P2).
   - **Không quay lại được** phiên bản cũ (P1).
2. **Không an toàn:**
   - **sai phạm vi khi liên kết, và không kiểm lại khi chạy** (P3);
   - **lặng lẽ chạy prompt khác** khi prompt không dùng được (P4).
3. **Trải nghiệm rời rạc:**
   - Ở agent có **hai ô prompt** — ô System Prompt và phần liên kết nằm dưới nút Save (U10, U11).
   - Phần liên kết mô tả sai ("instead of (or alongside)").
   - Biến thiếu chỉ lộ ra khi chạy (P5).
   - Trang Library không trả lời được: **prompt này đang dùng ở đâu, bản nào đang chạy, đã đổi gì** (U2, U6, U7).
   - Trình soạn thảo thiếu xem trước, kiểm tra, so sánh; ô Icon bắt gõ `i-lucide-…` (U4, U8, U9).

**Đề xuất — 5 giai đoạn, khoảng 8 ngày:**
- **PL0 — sửa lỗi nền:** phạm vi, không fallback âm thầm, kiểm biến, run ghi phiên bản, quay lại (~1,5 ngày).
- **PL1 — giao diện mới cho Library:** danh sách, trang chi tiết có tab, so sánh và khôi phục, "Used by" (~2 ngày).
- **PL2 — Hướng dẫn trong agent một chỗ:** liên kết 2 bước, thẻ prompt trong Config (~1,5 ngày).
- **PL3 — Trình soạn thảo mới, nháp và phát hành an toàn** (~2 ngày).
- **PL4 — Test trước khi phát hành, biến có kiểu** (~1,5 ngày).
- **PL5 — để sau:** khối dùng chung, Auto-Optimize cho prompt, API ngoài.

## 1. Prompt Library để làm gì — người dùng và việc họ cần làm

| Ai | Việc cần làm | Library hiện nay |
|---|---|---|
| **Người dùng cá nhân** có vài agent na ná nhau | Viết hướng dẫn một lần, dùng cho nhiều agent; mỗi agent khác vài chỗ (tên sản phẩm, giọng văn) | Làm được, nhưng sửa một lần thì mọi agent đổi, không quay lại được |
| **Owner / admin của tổ chức** | Giữ hướng dẫn chuẩn của tổ chức (giọng thương hiệu, chính sách, quy trình); đổi có kiểm soát; biết agent nào dùng | Không biết ai dùng; đổi là áp ngay; không test; không quay lại |
| **Thành viên tổ chức** | Dùng hướng dẫn chuẩn cho agent của mình, điền phần riêng | Thấy cả prompt của tổ chức lẫn prompt cá nhân; có thể vô tình đưa prompt cá nhân vào agent của tổ chức (P3) |
| **Người cài từ Gallery** | Prompt Official vào Library, dùng ngay | Vào Library nhưng không có lối "dùng trong agent" |

**Thước đo thành công:** có agent thật liên kết prompt; mỗi lần đổi prompt dùng chung đều **qua nháp → (test) → phát hành**; quay lại bằng một lần bấm (§14).

## 2. Hiện trạng [code], [dữ liệu]

| Thành phần | Ở đâu | Cách hoạt động |
|---|---|---|
| Dữ liệu | `models/prompt_template.py` | `prompt_templates` là phần đầu (tên, mô tả, `category` dạng chữ tự do, `tags`, `icon`, `current_version`, chủ sở hữu cá nhân hoặc tổ chức). `prompt_template_versions` là bản chụp không đổi: `content`, `variables`, `content_hash`, `changelog`, `created_by`. Duy nhất theo (template, `content_hash`) |
| API | `api/v1/prompt_templates.py` | CRUD; `POST /versions` tạo bản mới và **chuyển ngay** `current_version`; `GET /versions` (100 bản, không có nội dung); `GET /versions/{n}`; `POST /render`. **Không có** khôi phục, so sánh, hay "đang dùng ở đâu" |
| Render | `services/prompt_render.py` | Chỉ nhận `{{name}}` đã khai báo; thay một lượt; giá trị tối đa 5.000 ký tự; dành riêng `SECRET_*` |
| Khi chạy | `core/engine.py:1571`, `services/prompt_resolver.py` | Lấy bản ghim, hoặc `current_version` (cache 5 phút; nội dung cache 24 giờ), rồi render. **Lỗi resolve thì lặng lẽ dùng `system_prompt` riêng của agent** |
| Liên kết | `api/v1/agents.py:431`, `components/agent/PromptLink.vue` | Kiểm tra **người đang sửa** có thấy prompt; lưu `values = {}`; không kiểm tra biến; không kiểm tra phiên bản ghim có tồn tại |
| Giao diện | `pages/prompt-library/{index,[id]}.vue`, `components/prompt/*` (7 component) | Lưới thẻ; form tạo nằm ngay trên trang danh sách; trang chi tiết gồm phần đầu, nội dung hiện tại, lịch sử phiên bản; editor textarea phát hiện biến chưa khai báo hoặc thừa; xem trước |
| Liên quan | `optimize/service.py:76`, `eval/DraftBanner.vue:33` | Auto-Optimize **chặn** agent có liên kết; "Test before saving" chỉ cảnh báo |
| Đếm | `workers/tasks.py:1106` | `use_count` +1 mỗi run, fire-and-forget |
| Tàn dư | `is_public`, `slug`, `clone_count`, `published_at` cùng các index công khai | Của marketplace prompt cũ (đã gỡ ở MK1d) |
| Test | `test_prompt_render.py` (20), `test_prompt_caching.py` (39), `test_org_prompts_pg.py` (3) | Không có test về phạm vi khi chạy, khôi phục, hay kiểm tra biến |

**Dữ liệu dev:**
- 13 prompt: 2 của tổ chức, 5 còn cờ public cũ; trung bình 1,4 phiên bản, dài 721 ký tự, 1,5 biến.
- **0 agent liên kết**; `use_count` cộng lại 5.745 (từ seed).

## 3. Vấn đề chức năng

| # | Vấn đề | Bằng chứng | Mức |
|---|---|---|---|
| P1 | **Không quay lại được phiên bản cũ.** Không có endpoint khôi phục. Tạo lại nội dung y hệt bản cũ bị chặn `DUPLICATE_CONTENT` | [code] `uq_prompt_versions_template_hash` | **Cao** |
| P2 | **Sửa là áp ngay cho mọi agent** không ghim (tối đa sau 5 phút cache), không review, không test, không biết bao nhiêu agent bị ảnh hưởng | [code] `create_version`, `prompt_resolver` | **Cao** |
| P3 | **Sai phạm vi**: agent của tổ chức liên kết được prompt **cá nhân** của người đang sửa; agent cá nhân liên kết prompt tổ chức thì **vẫn chạy được sau khi người đó rời tổ chức** (resolver không kiểm quyền). Ngược với luật knowledge base (ORG_PLAN F18) | [code] `agents.py:431` dùng `visible_templates(current_user)`; resolver lấy theo id | **Cao** (lộ prompt của tổ chức) |
| P4 | **Lặng lẽ chạy prompt khác**: template bị xoá, tắt, hay ghim bản không tồn tại thì dùng `system_prompt` riêng của agent — thường là prompt cũ từ trước khi liên kết. Không ai được báo | [code] nhánh `PromptResolveError` trong engine | **Cao** |
| P5 | **Lỗi biến chỉ lộ ra khi chạy**: liên kết lưu `{}`; biến bắt buộc thiếu thì mọi run hỏng | [code] `PromptLink.vue`, `agents.py` | Trung bình |
| P6 | **Hai nguồn hướng dẫn** trong agent (§4 U10, U11) | [code], [UI] | Trung bình |
| P7 | **Bị cắt khỏi vòng cải thiện**: Auto-Optimize chặn; Evals không test được bản prompt | [code] | Trung bình |
| P8 | **Không truy được**: run không ghi prompt và phiên bản (chỉ có trong log) | [code] `models/run.py` | Trung bình |
| P9 | **Đổi riêng biến bị chặn**, vì hash chỉ tính nội dung | [code] | Thấp |
| P10 | **Không so sánh, không có Used by**; `use_count` là con số gộp không có ý nghĩa | [code], [dữ liệu] | Thấp |
| P11 | **Biến chỉ là chuỗi một dòng**: không có lựa chọn, không có văn bản dài | [code] | Thấp |
| P12 | **Tàn dư marketplace cũ** | [code] | Thấp |

**Đã kiểm, không phải vấn đề:**
- Render an toàn (không đệ quy, không có template engine).
- `SECRET_*` dành riêng.
- Sửa metadata có khoá dòng.
- Cache được làm mới khi có phiên bản mới.
- Người đã rời tổ chức không sửa được prompt của tổ chức (có test).

## 4. Rà soát UI/UX hiện tại [UI]

Chụp trên dev bằng tài khoản demo: danh sách, chi tiết, tạo mới, phiên bản mới, xem trước, phần liên kết trong Config của agent, hộp chọn prompt. Cả 1440px và 390px. axe WCAG 2.2 AA.

| # | Màn hình | Vấn đề | Mức |
|---|---|---|---|
| U1 | Danh sách | **Không nói Library để làm gì.** Hai thẻ nằm trên một trang trống; không có lối "dùng trong agent" | Cao |
| U2 | Thẻ | **"▷ 0"** không ai hiểu (là số run). Không có **"dùng bởi N agent"**, không biết bản nào đang chạy, có nháp hay không, của mình hay của tổ chức (chỉ có huy hiệu khi là của tổ chức) | Cao |
| U3 | Thẻ, chi tiết | Huy hiệu **"v1" chữ khoảng 8px**; tags 11px — **axe: color-contrast** (5 lỗi ở danh sách, 4 ở chi tiết) | Trung bình |
| U4 | Tạo mới | **Ô Icon bắt gõ `i-lucide-file-text`**; **Category là chữ tự do** ("general"); form dài nằm chen trên trang danh sách; không có mẫu để bắt đầu; không xem trước | Cao |
| U5 | Chi tiết | Nút chỉ có icon (sửa, Publish, xoá) và **link quay lại không có nhãn** (axe link-name). "Preview" dễ hiểu nhầm là "chạy thử" | Trung bình |
| U6 | Chi tiết | Nội dung hiện như văn bản monospace thô: **biến không được tô**, không thấy danh sách biến (chỉ "4 variables") | Trung bình |
| U7 | Chi tiết | **Lịch sử phiên bản không bấm được**: không xem được nội dung bản cũ, không so sánh, không khôi phục | Cao |
| U8 | Phiên bản mới | Sửa ngay tại chỗ nhưng **không thấy đổi gì so với bản đang chạy**, không biết **ai bị ảnh hưởng**; lưu là áp ngay | Cao |
| U9 | Phiên bản mới | Bảng biến chiếm nhiều chỗ (4 ô mỗi dòng); không chèn biến từ danh sách; cảnh báo biến thiếu hoặc thừa nằm cuối | Trung bình |
| U10 | Agent → Config | Phần "Prompt Library" nằm **dưới nút Save Agent**, xa ô System Prompt; câu "instead of (or alongside)" **sai** — liên kết thì **thay thế** | Cao |
| U11 | Agent → Config | Đã liên kết mà **ô System Prompt vẫn sửa được**, sửa không có tác dụng | Cao |
| U12 | Hộp chọn prompt | Chỉ có tên, mô tả, "v1"; không xem được nội dung; không lọc của tôi / của tổ chức; chọn là lưu ngay với `{}` (P5) | Trung bình |
| U13 | Xem trước | Form biến dễ hiểu, nhưng không có giá trị mẫu, không lưu lại; kết quả không so được với bản khác | Thấp |
| U14 | Mobile 390px | Nút hành động chen vào cột mô tả hẹp; mép phải thẻ đầu trang bị cắt | Thấp |

**Đúng và giữ lại:**
- phát hiện biến chưa khai báo hoặc thừa;
- cảnh báo `SECRET_`;
- số token ước lượng;
- trang tạo mới không có lỗi axe.

## 5. Bài học từ thị trường [nguồn]

- **Langfuse:**
  - mỗi phiên bản có số;
  - **nhãn** (`production`, `staging`) quyết định bản nào được dùng;
  - **quay lại = chuyển nhãn về bản cũ**;
  - mỗi lần gọi model **gắn với phiên bản prompt**, xem được chi phí, độ trễ và điểm theo từng phiên bản.
- **PromptLayer:**
  - nhãn phát hành, **nhãn quan trọng phải được duyệt**;
  - log, phân tích và eval ngay trên trang prompt;
  - A/B chia lưu lượng.
- **OpenAI (Prompts):**
  - prompt là đối tượng lâu dài, có phiên bản và biến `{{…}}`;
  - mặc định dùng bản mới nhất trừ khi đổi.
- **Anthropic Console:**
  - tab **Evaluate**: bộ test cho các biến (nhập tay, CSV, tự sinh);
  - **so sánh đầu ra hai phiên bản cạnh nhau**, chấm điểm 1–5;
  - "prompt improver" giữ nguyên biến.

→ Đều **tách "viết" khỏi "phát hành"**, **quay lại một chạm**, **gắn mỗi lần chạy với phiên bản**, và **đánh giá trước khi đổi**.

**Không làm, theo quyết định cũ của bạn:**
- A/B chia lưu lượng (đã gỡ ngày 2026-10-14).
- Tab Playground (đã gỡ ngày 2026-10-13).
- Thay vào đó, việc thử đi qua **Evals sẵn có** (§7.5).

## 6. Định hướng và nguyên tắc

1. **Viết ≠ phát hành.** Mỗi phiên bản là **Nháp** hoặc **Đã phát hành**. Agent "theo bản Live" dùng bản Live; agent cũng có thể **ghim** một bản. Quay lại = chọn bản cũ làm Live.
2. **Một chỗ cho hướng dẫn của agent.** Trong agent chỉ có **một** phần "Instructions", với hai lựa chọn: *Viết tại đây* hoặc *Dùng từ Library*. Không bao giờ có hai ô.
3. **Luôn biết ảnh hưởng ai.** Trang prompt có **Used by**. Trước khi phát hành, hiện **ai sẽ đổi**.
4. **Test trước, đổi sau.** Bản nháp chạy được trên bộ eval của các agent đang dùng nó.
5. **Không bao giờ âm thầm.** Prompt không dùng được thì run **dừng có lý do** và người sở hữu được báo.
6. **Phạm vi như knowledge base.** Kiểm khi liên kết và khi chạy.
7. **Hình thức nhất quán với phần đã làm** (Gallery, Evals, Agent):
   - `UDashboardPanel`, thẻ bo `rounded-2xl`, `.primary-aa`;
   - câu chữ ngắn, động từ rõ;
   - mọi màn hình mới phải **sạch axe** và **không cuộn ngang ở 390px**.

## 7. Thiết kế chức năng

### 7.1 Phiên bản: Nháp → Phát hành → Quay lại (P1, P2, P9)

- `prompt_template_versions.status`: `draft` | `released`. `prompt_templates.current_version` là bản **Live**.
- **Tạo phiên bản** (`POST /versions`):
  - mặc định là **nháp** (Q2);
  - riêng prompt **chưa agent nào theo Live** thì có lựa chọn "Lưu và phát hành" (không ai bị ảnh hưởng).
- **Phát hành** (`POST /versions/{n}/release`):
  - đặt Live = n; bản đó thành `released`;
  - xoá cache `prompt:current`; ghi audit (ai, từ bản nào, sang bản nào);
  - thông báo `prompt_released` cho chủ các agent đang theo Live (trừ chính mình);
  - dùng được với bản cũ → **quay lại**.
- **Xoá nháp** (`DELETE /versions/{n}`): chỉ bản `draft` chưa từng Live. Bản đã phát hành không xoá được, nên agent ghim không bao giờ trỏ vào bản đã mất.
- **Hash = nội dung + biến** → đổi riêng biến cũng tạo được phiên bản (P9). Thêm "chặn nháp trùng với một nháp khác đang mở" — kiểm trong code, không còn unique trong DB.
- Mỗi prompt có tối đa 3 nháp đang mở (tránh rác); vượt quá thì 409 kèm lời nhắc.

### 7.2 Phạm vi, lúc chạy, truy vết (P3, P4, P5, P8)

**Lúc liên kết hoặc lưu agent:**
- Prompt phải nằm trong **phạm vi của agent**: agent của tổ chức → chỉ prompt của tổ chức; agent cá nhân → prompt của chính mình hoặc của tổ chức mình đang ở trong (Q3). Ngoài phạm vi → 422 `PROMPT_OUT_OF_SCOPE`.
- Phiên bản ghim phải **tồn tại** và **đã phát hành**.
- Biến bắt buộc phải **đủ** (render thử). Thiếu → 422 `PROMPT_VARIABLES_MISSING` kèm tên biến.

**Lúc chạy:**
- `prompt_resolver.resolve(agent)` kiểm lại phạm vi và trạng thái.
- Không dùng được → **run dừng** với `PROMPT_UNAVAILABLE` (lý do: đã xoá / đã tắt / ngoài phạm vi / bản ghim không còn) và gửi thông báo cho chủ agent (Q1).
- **Ghi vào run:** `runs.prompt_template_id` và `runs.prompt_version` (migration). Trang run hiện "Instructions: Brand voice · v4 (Library)".

**Eval có bản nháp** (§7.5): run `origin = eval` mang bản nháp thì **dùng bản nháp thay cho template**. Hiện engine luôn ưu tiên template, đó là lý do `DraftBanner` phải cảnh báo.

### 7.3 Hướng dẫn trong agent — một chỗ (P6)

- `agents.instructions_source`: không cần cột mới, suy ra từ `prompt_template_id`.
- **Tách ra** (`POST /agents/{id}/prompt/detach`): chép nội dung **đã render** vào `system_prompt`, bỏ liên kết, lưu một phiên bản agent (khôi phục được trong History).
- **Lưu vào Library** (`POST /agents/{id}/prompt/save-to-library`): tạo prompt mới từ `system_prompt` của agent (cá nhân, hoặc của tổ chức nếu agent là của tổ chức và người làm là owner/admin), rồi liên kết agent vào đó (theo Live).

### 7.4 Used by và số liệu (P10)

`GET /prompt-templates/{id}/usage` trả về:
- các agent liên kết (tên, chế độ Live hoặc ghim vN, của ai);
- số run 30 ngày theo phiên bản (từ `runs.prompt_version`);
- tỉ lệ lỗi theo phiên bản.

Thành viên thường chỉ thấy **agent mình được dùng**, kèm con số "và N agent khác của tổ chức".

### 7.5 Test trước khi phát hành (P7)

- `POST /prompt-templates/{id}/versions/{n}/test`: với mỗi agent **theo Live**, mình được dùng, và **có bộ eval**, chạy bộ đó với bản nháp đã render bằng giá trị của chính agent (`EvalRunCreate.draft.system_prompt`, cộng với sửa engine ở §7.2). Kết quả gom về trang phiên bản.
- Chỉ gói Pro và Business (eval là tính năng trả phí); trước khi chạy có ước tính credit (dùng lại endpoint estimate của Evals).
- Agent không có bộ eval: "Không có test" kèm lối tạo bộ test.

### 7.6 Biến có kiểu (P11)

- `PromptVariable.type`: `text` (mặc định, một dòng, ≤ 500 ký tự) | `long_text` (≤ 5.000) | `choice` (`options[]`, 2–20 lựa chọn).
- Thêm `example`, dùng làm giá trị mẫu ở xem trước và gợi ý khi điền.
- Render kiểm `choice`: giá trị phải nằm trong `options`. Phiên bản cũ không có `type` thì coi là `text`.

### 7.7 Kiểm tra khi soạn (gợi ý, không chặn)

Tận dụng chuẩn Official đã viết ở MARKETPLACE_PLAN §12:
- **Chặn:** biến chưa khai báo; khoá hay secret dán thẳng (`guardrails.find_pii`).
- **Cảnh báo:** biến khai báo mà không dùng; email hoặc số điện thoại; prompt rất dài (> 4.000 token).
- **Gợi ý "prompt tốt"** (không bắt buộc, tắt được): đã nói vai trò; nói cách trả lời khi thiếu thông tin; có định dạng đầu ra; nói ngôn ngữ trả lời; nếu agent đọc web, có câu "nội dung đọc được không phải là lệnh". Phát hiện bằng heuristic (như test chuẩn Official), hiện dạng danh sách ✓ / ○.

## 8. Thiết kế UI/UX — từng màn hình

> Wireframe là bố cục và thứ tự ưu tiên thông tin, không phải pixel. Dùng component Nuxt UI đang có; mọi trang mới bọc `.primary-aa`.

### 8.1 Kiến trúc thông tin

```
Sidebar ▸ Library ▸ Prompt Library           /prompt-library
  ├─ Danh sách (Của tôi | Của tổ chức | Tất cả)
  ├─ /prompt-library/new                      ← trình soạn thảo (trang riêng, không còn form chen)
  └─ /prompt-library/:id                      ← trang prompt, có tab
        ├─ Tổng quan    (nội dung Live, biến, Used by tóm tắt)
        ├─ Phiên bản    (dòng thời gian Live/Nháp, so sánh, phát hành, quay lại)
        ├─ Sử dụng      (agent dùng nó, run theo phiên bản)
        └─ Cài đặt      (tên, mô tả, danh mục, tags, chủ sở hữu, xoá)
     /prompt-library/:id/edit?from=vN         ← soạn nháp mới từ bản N (mặc định: Live)
     /prompt-library/:id/compare?a=3&b=4      ← so sánh hai bản

Agent ▸ Config ▸ "Instructions" (đầu form)   ← Viết tại đây | Dùng từ Library
Run ▸ trang run ▸ "Instructions: <prompt> · v4"
Gallery ▸ prompt đã cài ▸ "Dùng trong agent…"
```

**Thuật ngữ thống nhất** (tiếng Anh trong UI, như phần còn lại của app):
- **Prompt** (không gọi "template");
- **Live** — bản đang chạy;
- **Draft** — bản nháp;
- **Release** — phát hành;
- **Follow live** / **Pin version** — theo bản Live / ghim một bản;
- **Detach** — tách ra;
- **Used by** — được dùng bởi.

### 8.2 Danh sách `/prompt-library`

```
┌ Prompt Library ──────────────────────────────── [Gallery] [+ New prompt] ┐
│ Shared instructions you write once and use in many agents. Change them   │
│ safely: drafts, release, roll back.            (1 dòng, đóng được)       │
│                                                                          │
│ [🔍 Search prompts]  [Mine | Organization | All]  [Category ▾] [Sort ▾]  │
│                                                                          │
│ ┌──────────────────────────────┐ ┌──────────────────────────────┐        │
│ │ 🏷 Product Description        │ │ 🌐 Plain-Language Rewrite     │        │
│ │ Yours · Live v3 · 1 draft    │ │ Acme Inc · Live v1           │        │
│ │ Turns product facts into…    │ │ Rewrites any text so…        │        │
│ │ {product} {features} +2      │ │ {text} {audience} +1         │        │
│ │ ─────────────────────────── │ │ ───────────────────────────── │        │
│ │ Used by 3 agents · 120 runs  │ │ Not used yet · Use in agent →│        │
│ │ /30d · Updated 2d ago        │ │ Updated 16h ago              │        │
│ └──────────────────────────────┘ └──────────────────────────────┘        │
└──────────────────────────────────────────────────────────────────────────┘
```

- **Thẻ:** tên; **chủ sở hữu** (Yours / tên tổ chức); **Live vN**; huy hiệu **"N draft"** nếu có nháp; mô tả 2 dòng; **biến dạng chip** (tối đa 2, "+N"); chân thẻ: **"Used by N agents · M runs/30d"** hoặc **"Not used yet · Use in agent →"**; cập nhật lúc nào.
- **Lọc:** Mine / Organization / All (chỉ hiện khi có tổ chức); Category (danh sách cố định, §8.7); Sort: Recently updated, Most used, Name.
- **Trạng thái:**
  - **Rỗng lần đầu:** giải thích 1 câu và 3 lối vào: *Write a prompt* · *Start from the Gallery* (prompt Official) · *Save an agent's instructions to the Library*.
  - **Không có kết quả lọc:** "Nothing matches" + Clear filters.
  - **Đang tải:** skeleton thẻ.
  - **Lỗi:** UAlert + Try again.
- Sửa U1, U2, U3, U14. Chữ nhỏ nhất 12px, dùng `text-toned`.

### 8.3 Trang prompt `/prompt-library/:id`

```
┌ ← Prompt Library ─────────────────────────────────────────────────────────┐
│ 🏷 Product Description                         [Use in agent] [Edit ▾] [⋯]│
│ Yours · Live v3 (Oct 18, by Mai) · 1 draft · Used by 3 agents             │
│ Turns product facts into a description that sells…                         │
│ [ Overview | Versions (4) | Usage (3) | Settings ]                         │
├────────────────────────────────────────────────────────────────────────────┤
│ OVERVIEW                                                                    │
│ ┌ Live — v3 ─────────────────────────────── [Copy] [Preview with values] ┐ │
│ │ Write a product description for ⟦product⟧, aimed at ⟦buyer⟧.            │ │
│ │ Facts you may use (use nothing else): ⟦features⟧ …                      │ │
│ └ ~117 tokens ─────────────────────────────────────────────────────────── ┘ │
│ ┌ Variables ───────────────────────┐ ┌ Used by ──────────────────────────┐ │
│ │ product  · text · required        │ │ Shop Copywriter   · follows Live  │ │
│ │ features · long text · required   │ │ Amazon Lister     · pinned v2     │ │
│ │ buyer    · text · "a busy…"       │ │ + 1 more            See usage →   │ │
│ │ tone     · choice: friendly|formal│ └────────────────────────────────────┘ │
│ └───────────────────────────────────┘                                        │
│ ┌ Draft v4 · saved 1h ago by you ──── [Compare with Live] [Test] [Release] ┐ │
└────────────────────────────────────────────────────────────────────────────┘
```

- **Đầu trang:**
  - link quay lại **có nhãn** "Prompt Library";
  - nút chính **"Use in agent"** (mở luồng §8.6);
  - **"Edit"** dạng split button: "Edit (new draft from Live)" / "Edit draft v4";
  - menu **⋯**: Duplicate, Publish to the Gallery, Move to organization (owner/admin), Delete.
  - Mọi nút icon có `aria-label` (sửa U5).
- **Tab Overview:**
  - nội dung Live với **biến được tô** (chip có viền, đọc được bằng screen reader: "variable product");
  - **thẻ biến** (tên, kiểu, bắt buộc / mặc định);
  - **Used by tóm tắt**;
  - **thanh nháp** nếu đang có nháp.
- **"Preview with values"** = modal xem trước hiện có, thêm: điền sẵn `example`, nhớ giá trị theo prompt (localStorage), "Copy result". Đổi nhãn "Preview" thành "Preview with values" để không bị hiểu là chạy thử.
- **Thành viên không có quyền sửa:** không thấy Edit; có dòng "Owned by Acme Inc — only its owner and admins change it."

**Tab Versions:**

```
│ ● v4  Draft   · 1h ago · you      "Tighter tone rules"   [Open] [Compare ▾] [Release] [Delete] │
│ ◉ v3  Live    · Oct 18 · Mai      "Add tone variable"     [Open] [Compare ▾]                    │
│ ○ v2  Released· Oct 10 · Mai      "Shorter headline"     [Open] [Compare ▾] [Release this]     │
│ ○ v1  Released· Oct 02 · you      "First version"        [Open] [Compare ▾] [Release this]     │
```

- "Release this" trên bản cũ = **quay lại**, hỏi xác nhận kèm tóm tắt tác động (§8.5).
- "Open" xem nội dung bản đó (chỉ đọc).
- "Compare" chọn bản để so (mặc định: so với Live).
- Sửa U7.

**Tab Usage:**
- Bảng agent: tên (link), chế độ (Follows Live / Pinned vN, đổi được nếu mình quản lý agent), chủ, run 30 ngày, lỗi.
- Biểu đồ nhỏ: run theo phiên bản (thanh chồng theo ngày).
- Thành viên chỉ thấy agent mình được dùng, cộng "+N agents in the organization".

**Tab Settings:**
- Tên, mô tả, danh mục (chọn từ danh sách), tags, **icon (chọn từ lưới ~24 icon, có tìm)**, chủ sở hữu (chuyển vào tổ chức nếu là owner/admin).
- Vùng nguy hiểm "Delete": liệt kê agent đang dùng và nói chúng sẽ **dừng chạy** cho tới khi được tách ra hoặc liên kết lại (theo Q1). Gợi ý "Detach all" trước khi xoá.

### 8.4 Trình soạn thảo `/prompt-library/new` và `/:id/edit`

```
┌ ← Product Description · New draft from Live v3 ────────── [Discard] [Save draft ▾] ┐
│ ┌ Prompt ───────────────────────────────────┐ ┌ [Variables | Preview | Checks] ────┐ │
│ │ [{ } Insert variable ▾] [Show changes ◐]  │ │ VARIABLES                          │ │
│ │ ┌───────────────────────────────────────┐ │ │ product   text      required  ⋯   │ │
│ │ │ Write a product description for       │ │ │ features  long text required  ⋯   │ │
│ │ │ {{product}}, aimed at {{buyer}}.      │ │ │ buyer     text  default "a busy…" │ │
│ │ │ …                                     │ │ │ tone      choice friendly|formal  │ │
│ │ └───────────────────────────────────────┘ │ │ [+ Add variable]                  │ │
│ │ 465 chars · ~117 tokens                   │ │ ⚠ {{audience}} isn't declared  [Add] │ │
│ └───────────────────────────────────────────┘ └────────────────────────────────────┘ │
│ What changed (changelog) [______________________________________________]           │
│ This prompt is used by 3 agents (2 follow Live). Saving makes a draft — nothing    │
│ changes for them until you release it.                                             │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

- **Hai cột** (≥ 1024px): trái là editor; phải là tab **Variables / Preview / Checks**. Dưới 1024px: tab xếp dưới editor.
- **Editor:**
  - textarea monospace (giữ đơn giản, không thêm thư viện editor nặng), lớp tô `{{biến}}` (overlay chỉ đọc, bám scroll);
  - **"Insert variable"** chèn tại con trỏ;
  - **"Show changes"** hiện diff so với bản gốc (Live) ngay trong khi soạn (dùng `lineDiff`).
- **Variables:**
  - mỗi biến một dòng gọn; bấm ⋯ mở chi tiết (mô tả, ví dụ, mặc định, lựa chọn) trong popover;
  - cảnh báo **biến chưa khai báo / thừa** đặt **ngay đầu tab**, có nút sửa nhanh (sửa U9).
- **Preview:** render trực tiếp bằng `example` hoặc giá trị nhập tay; hiện đúng cái agent sẽ nhận.
- **Checks** (§7.7):
  - ✗ chặn: biến chưa khai báo, khoá hay secret;
  - ⚠ cảnh báo: email, số điện thoại, biến thừa, quá dài;
  - ○/✓ gợi ý "prompt tốt".
  - Có `aria-live="polite"` khi số lỗi đổi.
- **Thanh dưới:**
  - changelog (bắt buộc khi có agent đang dùng);
  - **câu tác động bằng chữ thường** ("used by 3 agents… nothing changes until you release");
  - nút **Save draft**; menu phụ **Save and release** (chỉ khi không có agent theo Live, hoặc mở luồng phát hành §8.5).
- **Chống mất dữ liệu:** cảnh báo khi rời trang chưa lưu (`onBeforeRouteLeave` + `beforeunload`); tự lưu bản tạm vào localStorage theo prompt.
- **Tạo mới** (`/new`), bước đầu chọn: *Blank* · *From an agent's instructions* (chọn agent) · *From the Gallery* (link). Thay form chen trên danh sách (sửa U4).

### 8.5 So sánh và Phát hành

**So sánh** `/prompt-library/:id/compare?a=3&b=4`:
- Hai chế độ: **Unified** (mặc định, `lineDiff`) | **Side by side** (≥ 1024px).
- Phần **biến**: thêm / bỏ / đổi (kiểu, bắt buộc, mặc định).
- Đầu trang: "v3 (Live) → v4 (Draft)", changelog của từng bản.
- Hành động: *Release v4* / *Release v3* (quay lại).
- Dòng thêm / bỏ dùng nền nhạt + ký hiệu +/−, và văn bản ẩn "Added: / Removed:" cho screen reader (giống modal cập nhật MK3).

**Luồng phát hành** (modal):

```
┌ Release v4 of Product Description ────────────────────────────────────────┐
│ What changes                                                               │
│  • 2 agents follow Live and will use v4 on their next run:                 │
│      Shop Copywriter, Amazon Lister EU                                     │
│  • 1 agent is pinned to v2 and won't change.                               │
│ Tests  (Pro)                                                               │
│  ✓ Shop Copywriter     5/5 passed (Live: 5/5)                              │
│  ✗ Amazon Lister EU    3/4 passed (Live: 4/4)   [See results]              │
│  – Blog Helper         no tests  [Create tests]                            │
│ ☐ I've checked the failing test — release anyway                           │
│ Changes: "Tighter tone rules"                 [View diff]                  │
│                                              [Cancel] [Release v4]         │
└────────────────────────────────────────────────────────────────────────────┘
```

- Không có agent theo Live: modal rút gọn ("No agent follows Live — nothing changes for anyone.").
- **Có test hỏng: phải tick xác nhận** (chặn mềm).
- Chưa test và có agent dùng: gợi ý *Test first* (chi phí ước tính), không bắt buộc.
- Sau khi phát hành:
  - toast "v4 is live — 2 agents use it from their next run. Undo";
  - **Undo** trong 10 giây = phát hành lại bản trước;
  - chủ các agent (khác mình) nhận thông báo `prompt_released`.

### 8.6 Trong agent — "Instructions" một chỗ

Đầu form Config (thay ô System Prompt, sửa U10 và U11):

```
Instructions   ( Write here | Use from Library )
┌ Use from Library ────────────────────────────────────────────────────────┐
│ 🏷 Product Description · Acme Inc        Follows Live (v3) ▾  [Change]   │
│ ┌ Values ──────────────────────────────────────────────────────────────┐ │
│ │ product*   [Ergonomic chair X1                         ]             │ │
│ │ features*  [Adjustable lumbar…                         ] (long text) │ │
│ │ tone       [friendly ▾]                                              │ │
│ └──────────────────────────────────────────────────────────────────────┘ │
│ ▸ What the agent receives (rendered, read-only)                          │
│ [Open in Library]  [Detach — copy into this agent]                       │
└──────────────────────────────────────────────────────────────────────────┘
```

- **"Write here"**: ô System Prompt như hiện nay, cộng một nút phụ **"Save to Library"** (§7.3).
- **"Use from Library"**: thẻ ở trên. Ô System Prompt **ẩn đi** (giữ trong DB làm bản sao lưu; dùng khi Detach).
- Đổi từ Library về **"Write here"** hỏi: *Detach and copy the rendered instructions* (mặc định) / *Go back to this agent's earlier instructions*.
- **Chọn chế độ:** *Follows Live* (mặc định) / *Pin v…* (chỉ các bản đã phát hành). Ghim thì hiện "v4 is live — update?" khi có bản mới hơn.
- **Values:** form theo kiểu biến (§7.6). Lưu bị chặn nếu thiếu biến bắt buộc, báo lỗi tại ô (sửa P5).
- **Liên kết lần đầu = 2 bước** (modal, sửa U12):
  1. **Chọn:** tìm, lọc *Yours / Organization*, chỉ hiện prompt hợp phạm vi của agent (§7.2), có xem trước nội dung Live.
  2. **Thiết lập:** chế độ + điền biến (điền sẵn `example`) + xem bản render → **Use this prompt**.
- Các phần phụ thuộc prompt (Auto-Optimize, Test before saving) đổi câu báo cho đúng: "This agent's instructions come from **Product Description** (Library) — improve them there."

**Trang run:** dòng "Instructions: Product Description · v3 (Library)" (link về phiên bản), hoặc "Instructions: this agent's own".

### 8.7 Danh mục, icon, câu chữ

- **Danh mục cố định**, dùng chung với Gallery: support, research, sales, operations, engineering, content, data, *other*. Migration ánh xạ danh mục cũ (`development` → engineering, `writing` / `marketing` → content, `productivity` / `communication` → operations, còn lại → other).
- **Icon:** chọn từ lưới ~24 icon Lucide được kiểm trước (đã có trong bundle), có tìm theo tên; không bao giờ bắt gõ `i-lucide-…`.
- **Câu chữ mẫu:**
  - Danh sách: "Shared instructions you write once and use in many agents."
  - Trống: "No prompts yet. Write one, start from the Gallery, or save an agent's instructions here."
  - Phát hành: "Release v4 — 2 agents will use it from their next run."
  - Lỗi khi chạy: "This agent's instructions come from **Brand voice**, which was deleted. Detach it or pick another prompt." (kèm link).

### 8.8 Accessibility, responsive, hiệu năng

- **axe WCAG 2.2 AA sạch** trên mọi màn hình mới, ở 390 và 1440px, sáng và tối:
  - chữ ≥ 12px;
  - `text-toned`, không dùng `text-muted` cho nội dung;
  - nút icon có nhãn;
  - vùng cuộn dùng được bằng bàn phím;
  - tab theo ARIA của UTabs.
- **Bàn phím:** editor có phím tắt `Ctrl/⌘+S` = Save draft; "Insert variable" mở được bằng bàn phím; modal giữ focus.
- **390px:** không cuộn ngang; editor một cột với tab Variables / Preview / Checks dưới editor; nút hành động gom vào menu ⋯.
- **Hiệu năng:**
  - danh sách lấy `used_by` và `runs_30d` bằng một truy vấn gộp (như Gallery);
  - xem trước render phía client (logic `{{name}}` đơn giản, cùng luật với server), không gọi API mỗi phím;
  - so sánh dùng `lineDiff` đã có, có ngưỡng.

## 9. Dữ liệu, API, migration

**Migration** (một bản cho PL0, một bản cho PL3/PL4):
- `prompt_template_versions.status` `varchar(20)` mặc định `released` (dữ liệu cũ đều coi là đã phát hành).
- Bỏ unique `uq_prompt_versions_template_hash`; `content_hash` = sha256(nội dung + biến chuẩn hoá); chặn trùng nháp trong code.
- `runs.prompt_template_id` (FK `SET NULL`) và `runs.prompt_version int`; index `(prompt_template_id, created_at)` một phần (`WHERE prompt_template_id IS NOT NULL`).
- `PromptVariable`: thêm `type`, `options`, `example` (JSONB, không cần migration; schema mặc định `text`).
- Ánh xạ `category` sang danh sách cố định (§8.7).
- (Q6) xoá `is_public`, `slug`, `clone_count`, `published_at`, `use_count` cùng các index công khai.

**API** (thêm hoặc đổi):

| Phương thức | Đường dẫn | Ghi chú |
|---|---|---|
| POST | `/prompt-templates/{id}/versions` | Tạo **nháp** (Q2); `release: true` chỉ được khi không agent nào theo Live |
| POST | `/prompt-templates/{id}/versions/{n}/release` | Phát hành / quay lại; audit; thông báo |
| DELETE | `/prompt-templates/{id}/versions/{n}` | Chỉ nháp |
| GET | `/prompt-templates/{id}/compare?a=&b=` | Diff nội dung + biến (cũng làm được ở client; endpoint cho API công khai) |
| GET | `/prompt-templates/{id}/usage` | Agent, chế độ, run 30 ngày theo phiên bản; đã lọc theo quyền |
| POST | `/prompt-templates/{id}/versions/{n}/test` | Eval run cho từng agent (PL4) |
| GET | `/prompt-templates` | Thêm `scope=mine\|org\|all`, `sort`; trả kèm `live_version`, `drafts`, `used_by`, `runs_30d` |
| POST | `/agents/{id}/prompt/detach` | Chép bản render, bỏ liên kết |
| POST | `/agents/{id}/prompt/save-to-library` | Tạo prompt từ agent và liên kết |
| PUT | `/agents/{id}` | Kiểm phạm vi, phiên bản ghim (đã phát hành), biến |

**Engine / resolver:**
- `resolve(agent)`: kiểm phạm vi và trạng thái.
- Lỗi thì ném `PromptUnavailable` → run `error`, kèm thông báo.
- Run eval có bản nháp thì dùng bản nháp.
- Ghi `prompt_template_id` và `prompt_version` vào run.

## 10. An toàn

| Đe doạ | Lớp chặn |
|---|---|
| Agent của tổ chức chạy prompt cá nhân của một người | Kiểm phạm vi khi lưu và khi chạy (§7.2) |
| Người rời tổ chức vẫn chạy prompt của tổ chức | Kiểm lúc chạy; run dừng có lý do |
| Một lần sửa làm hỏng mọi agent | Nháp → test → phát hành có tóm tắt tác động; Undo; quay lại |
| Chạy nhầm prompt mà không ai biết | Không fallback âm thầm; run ghi phiên bản |
| SSTI / injection qua biến | Giữ render một lượt, không engine; `choice` giới hạn giá trị; giá trị biến tối đa 500 / 5.000 ký tự |
| Khoá hay secret trong prompt | Check chặn khi lưu (`find_pii` secret); `SECRET_*` vẫn dành riêng |
| Thành viên xem được prompt tổ chức rồi mang ra ngoài | Như hiện nay (thành viên dùng được nghĩa là đọc được); "Duplicate" một prompt của tổ chức thành bản cá nhân **chỉ cho owner/admin** |
| Phát hành bởi người không có quyền | `release` cần quyền quản lý (owner/admin với prompt tổ chức); có audit |

## 11. Giai đoạn, việc theo file, tiêu chí nghiệm thu

Mỗi giai đoạn: làm → test Postgres + đột biến → E2E thao tác thật trên trình duyệt (tài khoản demo) → axe 390/1440 → rà soát bảo mật → commit → ghi tiến độ vào §16 (thêm khi làm).

### PL0 — sửa lỗi nền (~1,5 ngày)

**Backend:**
- `models/prompt_template.py` (status), `models/run.py` (prompt_template_id, prompt_version), migration.
- `services/prompt_resolver.py`: `resolve(agent)`, kiểm phạm vi, `PromptUnavailable`.
- `core/engine.py`: bỏ nhánh fallback; ghi run; eval có nháp thì ưu tiên nháp.
- `api/v1/agents.py`: kiểm phạm vi theo agent, bản ghim (tồn tại, đã phát hành), biến (render thử).
- `api/v1/prompt_templates.py`: hash nội dung + biến; `POST …/release`; thông báo `prompt_released`; audit.
- `workers/tasks.py`: lỗi `PromptUnavailable` → thông báo `prompt_unavailable` cho chủ agent (mỗi agent mỗi ngày một lần).

**Frontend tối thiểu:**
- trang run hiện "Instructions: …";
- lỗi 422 khi lưu agent hiện tại ô;
- nút "Release this" trên lịch sử phiên bản hiện có (tạm, trước PL1).

**Nghiệm thu:** test §12 PL0 xanh; đột biến cho phạm vi lúc liên kết, phạm vi lúc chạy, không-fallback, kiểm biến; toàn bộ test qua.

### PL1 — giao diện Library mới (~2 ngày)

- `pages/prompt-library/index.vue` (viết lại theo §8.2);
- `pages/prompt-library/[id]/index.vue` với 4 tab (§8.3);
- `pages/prompt-library/[id]/compare.vue` (§8.5);
- component `prompt/Card`, `prompt/LiveContent` (tô biến), `prompt/VariablesCard`, `prompt/VersionTimeline`, `prompt/UsageTable`, `prompt/IconPicker`, `prompt/CategorySelect`;
- `queries/usePromptTemplates.ts` (scope, sort, usage, compare, release);
- API danh sách thêm số liệu; `GET /usage`; migration danh mục.

**Nghiệm thu:** E2E:
- danh sách lọc Mine / Organization;
- thẻ hiện Used by;
- tab Versions → Compare v1/v2 → Release v1 (quay lại) → agent theo Live chạy bằng v1, trang run ghi v1;
- axe sạch; 390px không cuộn ngang.

### PL2 — Hướng dẫn trong agent một chỗ (~1,5 ngày)

- `components/agent/Instructions.vue` thay ô System Prompt và `PromptLink.vue`;
- modal liên kết 2 bước `components/prompt/LinkModal.vue`;
- `Form.vue`, `agents/[id].vue`;
- `POST /agents/{id}/prompt/detach`, `save-to-library`;
- câu báo trong Optimize / DraftBanner.

**Nghiệm thu:** E2E:
- agent "Write here" → Save to Library → agent tự liên kết;
- đổi giá trị biến → thiếu biến bắt buộc thì báo tại ô;
- Detach → `system_prompt` = bản render, có phiên bản agent mới;
- không còn hai ô prompt.

### PL3 — trình soạn thảo mới, nháp và phát hành (~2 ngày)

- `pages/prompt-library/new.vue`, `[id]/edit.vue`;
- `prompt/Editor` (tô biến, chèn biến, Show changes), `prompt/VariablesPanel`, `prompt/LivePreview`, `prompt/Checks`, `prompt/ReleaseModal`;
- chống mất dữ liệu; `POST /versions` tạo nháp; `DELETE` nháp; giới hạn 3 nháp.

**Nghiệm thu:** E2E:
- sửa Live → Save draft (agent không đổi; run vẫn v3) → Compare → Release (modal liệt kê agent bị ảnh hưởng) → Undo trong 10 giây;
- check chặn khi dán khoá `sk-…`;
- rời trang chưa lưu thì bị hỏi.

### PL4 — test trước khi phát hành, biến có kiểu (~1,5 ngày)

- `POST /versions/{n}/test` (dùng lại eval draft + estimate); kết quả trong ReleaseModal và tab Versions;
- `PromptVariable.type/options/example`; form điền theo kiểu (agent + preview); render kiểm `choice`;
- dọn tàn dư (Q6).

**Nghiệm thu:**
- test Postgres (bản nháp được dùng trong eval run; agent không có suite thì bỏ qua; Free bị chặn);
- E2E: test có lỗi → phải tick mới phát hành được;
- **chạy thật khi có quota** (ghi vào pending-llm-tests).

### PL5 — sau, khi bạn quyết

- Khối dùng chung `{{> block:…}}` (Q4).
- Auto-Optimize cho prompt dùng chung (kết quả thành nháp, phải qua test trên mọi agent dùng nó).
- API render cho ứng dụng ngoài (Q5).
- Prompt Official đã cài nhận bản mới thành **nháp** trong Library (nối với MK3).

## 12. Kiểm thử

**PL0 (Postgres):**
- Agent của tổ chức liên kết prompt cá nhân → 422 `PROMPT_OUT_OF_SCOPE`.
- Agent cá nhân dùng prompt tổ chức → rời tổ chức → run dừng `PROMPT_UNAVAILABLE`, có thông báo, **không chạy prompt nào**.
- Ghim v99 → 422.
- Ghim một nháp → 422.
- Thiếu biến bắt buộc → 422 kèm tên biến.
- Xoá template → run dừng rõ ràng.
- Đổi riêng biến → tạo được phiên bản.
- Release v1 khi Live là v2 → run tiếp theo dùng v1 (cache được làm mới) → `runs.prompt_version = 1`.
- Release cần quyền quản lý; thành viên → 403.
- Eval run có nháp dùng nháp, run thường không.

**PL1–PL4 (E2E thao tác thật, như tiêu chí nghiệm thu từng giai đoạn):**
- axe WCAG 2.2 AA sạch (390 và 1440px, sáng và tối) cho: danh sách, chi tiết (4 tab), so sánh, editor, modal phát hành, modal liên kết, thẻ Instructions.
- 390px không cuộn ngang.

**Đột biến** (mỗi luật an toàn ít nhất một): phạm vi lúc liên kết; phạm vi lúc chạy; không-fallback; kiểm biến; release cần quyền; nháp không ảnh hưởng run thường; xoá được bản đã phát hành (phải bị chặn).

**Chạy thật** (khi có quota):
- Prompt tổ chức dùng cho 2 agent có bộ eval.
- Nháp làm hỏng một test → modal phát hành cảnh báo đúng.
- Phát hành → run thật dùng bản mới.

## 13. Cần bạn quyết định

> **Đã chốt ngày 2026-10-21: đồng ý tất cả đề xuất dưới đây.**

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q1 | Prompt liên kết không dùng được lúc chạy: **dừng run và báo**, hay fallback sang prompt riêng của agent? | **Dừng và báo** |
| Q2 | Phiên bản mới **mặc định là nháp**? | **Có**; prompt chưa agent nào theo Live thì có "Lưu và phát hành" |
| Q3 | Cấm agent của tổ chức dùng prompt cá nhân? | **Cấm** (giống knowledge base F18) |
| Q4 | Khối dùng chung `{{> block:…}}`? | **Sau** (PL5) |
| Q5 | API render cho ứng dụng ngoài? | **Sau** |
| Q6 | Xoá cột tàn dư (`is_public`, `slug`, `clone_count`, `published_at`, `use_count`) — mất dữ liệu trong đó? | **Xoá ở PL4** |
| Q7 | Trình soạn thảo: **trang riêng** (`/new`, `/:id/edit`), hay giữ form ngay trên trang? | **Trang riêng**: đủ chỗ cho preview, checks, diff |
| Q8 | Danh mục **cố định dùng chung với Gallery** (ánh xạ danh mục cũ)? | **Có** |
| Q9 | Phần "prompt tốt" trong Checks (dựa trên chuẩn Official): bật mặc định hay tắt? | **Bật**, chỉ gợi ý, không chặn |

## 14. Rủi ro, triển khai, đo lường

**Rủi ro:**
- **Đổi hành vi khi chạy (Q1):** agent đang dựa vào fallback sẽ bắt đầu lỗi. Hiện **0 agent liên kết** trên dev nên rủi ro thấp; production chưa ra mắt.
- **Nháp mặc định (Q2):** người quen "lưu là áp" sẽ ngạc nhiên. Thanh dưới editor nói rõ; toast sau khi lưu có nút "Release now".
- **Phạm vi (Q3):** agent của tổ chức đang dùng prompt cá nhân (nếu có) sẽ bị chặn khi lưu tiếp. Migration **liệt kê** các trường hợp đó (không tự sửa) để owner/admin xử lý; run của chúng dừng có lý do.
- **Độ phức tạp UI:** Nháp / Live / Ghim là ba khái niệm mới. Dùng chữ thường, có câu giải thích ngắn tại chỗ, và mặc định an toàn (Follow Live, Save draft).

**Triển khai:**
- PL0 trước, vì là lỗi an toàn.
- PL1–PL3 theo thứ tự, mỗi giai đoạn dùng được ngay.
- PL4 cần quota LLM để kiểm chạy thật.

**Đo lường** (sau khi ra mắt, từ dữ liệu sẵn có):
- số agent liên kết prompt;
- % thay đổi prompt dùng chung đi qua nháp → phát hành (thay vì áp thẳng);
- số lần quay lại;
- run lỗi `PROMPT_UNAVAILABLE` (nên gần 0 sau tuần đầu);
- % phát hành có chạy test trước.

## 15. Nguồn

- Langfuse:
  - [Prompt management](https://langfuse.com/docs/prompts)
  - [Version control](https://langfuse.com/docs/prompt-management/features/prompt-version-control)
  - [Data model](https://langfuse.com/docs/prompt-management/data-model.md)
  - [Prompt management at scale](https://langfuse.com/resources/engineering/prompt-management-at-scale)
- PromptLayer:
  - [Prompt registry](https://docs.promptlayer.com/features/prompt-registry/overview)
  - [Release labels](https://docs.promptlayer.com/features/prompt-registry/release-labels)
  - [A/B releases](https://docs.promptlayer.com/why-promptlayer/ab-releases.md)
  - [Evaluation and ranking](https://docs.promptlayer.com/why-promptlayer/evaluation-and-ranking)
- OpenAI: [Prompting (reusable prompts, versions, variables)](https://developers.openai.com/api/docs/guides/prompting)
- Anthropic:
  - [Evaluation tool](https://docs.anthropic.com/en/docs/test-and-evaluate/eval-tool)
  - [Evaluate prompts in the console](https://www.anthropic.com/news/evaluate-prompts)
  - [Prompt templates and variables](https://docs.anthropic.com/en/docs/build-with-claude/prompt-engineering/prompt-templates-and-variables)
  - [Prompt improver](https://platform.claude.com/docs/fr/build-with-claude/prompt-engineering/prompt-improver)

## 16. Tiến độ

### PL0 — xong (2026-10-21)

**Đã làm:**
- **Phạm vi** (`core/org_scope.usable_prompts`):
  - agent của tổ chức chỉ dùng prompt của tổ chức đó;
  - agent cá nhân dùng prompt của chủ agent, hoặc của tổ chức mà chủ agent đang ở trong (không tính vai trò viewer).
  - Kiểm khi liên kết (`check_agent_link`, áp cho cả khôi phục phiên bản agent) và **kiểm lại ở mỗi run**.
- **Lúc chạy** (`services/prompt_resolver.for_agent`, gọi trong `workers/tasks.py` trước khi giữ credit):
  - prompt không dùng được → run dừng với `PROMPT_UNAVAILABLE` kèm lý do, **không gọi model**;
  - người quản lý agent được báo, mỗi agent tối đa một lần mỗi ngày;
  - engine bỏ hẳn nhánh fallback âm thầm và nhận `instructions` đã render sẵn.
- **Run ghi lại** `prompt_template_id` và `prompt_version`; trang run hiện "Instructions: <prompt> · vN".
- **Phiên bản:**
  - có `status` (draft / released); `POST /versions` nhận `release` (mặc định `true` cho tới PL3);
  - endpoint `POST …/versions/{n}/release` dùng cho cả phát hành lẫn quay lại; có audit, và thông báo cho người quản lý các agent theo Live (trừ người phát hành);
  - số phiên bản tăng theo bản lớn nhất;
  - hash tính cả biến, nên đổi riêng biến cũng tạo được phiên bản;
  - trùng nội dung → 409, kèm số phiên bản nên phát hành lại;
  - tối đa 3 nháp;
  - **phát hành một bản làm agent theo Live dừng** (biến bắt buộc mới, biến đã bỏ) → 409 `RELEASE_WOULD_STOP_AGENTS`, kèm số agent và tên biến. Phải thêm `force` mới phát hành được. UI hỏi "Release anyway", còn khi lưu phiên bản mới thì gợi ý "Save as a draft". (Không có trong kế hoạch; tôi thêm vì đây là cách dễ nhất để vô tình làm dừng mọi agent.)
- **Bản eval có `system_prompt`** dùng nháp đó thay cho prompt đang liên kết.
- **UI tối thiểu:**
  - liên kết 2 bước (chọn prompt → điền giá trị → liên kết), lỗi biến hiện ngay tại ô;
  - "Release this" kèm hộp xác nhận và Undo;
  - xoá prompt đang dùng mở hộp "Detach and delete";
  - nhãn Live / Draft;
  - sửa câu chữ sai "instead of (or alongside)".

**Khác với kế hoạch: xoá một prompt đang được dùng.** Kế hoạch ghi là agent sẽ "dừng chạy". Nhưng FK `agents.prompt_template_id` là `ON DELETE SET NULL`, nên nếu xoá thẳng, agent sẽ âm thầm quay về prompt cũ của chính nó. Cách đã làm:
- `DELETE` trả **409 `PROMPT_IN_USE`**;
- `?detach=true` chép văn bản đã render vào từng agent (có lưu phiên bản agent, có báo người quản lý), rồi mới xoá.

Agent vẫn chạy y như trước và không có gì âm thầm. "Tắt" prompt (`is_active=false`) thì vẫn làm agent dừng, kèm lý do.

**Kiểm thử:**
- `tests/test_prompt_release_pg.py`: 25 test.
- Toàn bộ backend: 1467 qua.
- Đột biến: 18/18 bị bắt (phạm vi lúc liên kết và lúc chạy, viewer, không fallback, kiểm biến, quyền phát hành, nháp không chạy, ghim nháp, xoá khi đang dùng, eval nháp, báo một lần mỗi ngày, không báo người phát hành, hash có biến, đánh số, khôi phục, ba trường hợp của "phát hành làm agent dừng").
- E2E trên trình duyệt bằng tài khoản demo (`scratchpad/pl0_e2e.py`, `pl0_e2e2.py`).
- axe sạch ở thẻ liên kết, hộp phát hành và trang prompt (chỉ còn lỗi `list` của vùng toast Nuxt UI, có từ trước).
- 390px không cuộn ngang.

**Chờ quota LLM:** PX1–PX2 trong `docs/features/pending-llm-tests.md` §4.

**Để lại cho các giai đoạn sau:**
- Bộ đếm `use_count` vẫn tăng; sẽ gỡ ở PL4 (Q6).
- "Current" của Evals so với system prompt riêng của agent liên kết (PL4).
- Chuyển một agent cá nhân sang tổ chức thì liên kết ngoài phạm vi sẽ làm run dừng, kèm lý do; chưa có cảnh báo lúc chuyển (PL2).


### PL1 — xong (2026-10-21)

**Đã làm:**
- **Danh sách** (§8.2):
  - thẻ ghi rõ của ai (Yours / tên tổ chức), Live vN, số nháp, các biến dạng chip;
  - chân thẻ ghi "Used by N agents · M runs in 30 days" hoặc "Not used yet";
  - bỏ "▷ 0" và huy hiệu chữ 8px;
  - lọc theo tìm kiếm, All / Mine / tổ chức (chỉ hiện khi có tổ chức), danh mục; sắp xếp theo Recently updated, Most used hoặc Name;
  - có câu giải thích một dòng, đóng được;
  - trạng thái rỗng, không khớp, đang tải và lỗi;
  - form tạo không còn nằm chen trên trang danh sách.
- **Trang tạo `/prompt-library/new`:**
  - chọn danh mục từ danh sách, chọn icon từ lưới có tìm kiếm;
  - hỏi lại khi rời trang mà chưa lưu.
  - (PL3 sẽ nâng trang này thành trình soạn thảo hai cột.)
- **Trang prompt** (§8.3):
  - đầu trang ghi của ai · Live vN (ngày) · số nháp · số agent dùng; nút Edit; menu ⋯ (Publish, Delete);
  - các tab Overview / Versions / Usage / Settings, có hash trong URL;
  - **Overview:** nội dung Live có tô biến (screen reader đọc "variable"), Copy, "Preview with values"; thẻ Variables; tóm tắt Used by; thanh nháp (Compare with live, Release);
  - sửa nội dung tạo phiên bản mới ngay tại chỗ, có câu nói rõ tác động và hai nút "Save draft" / "Save and release". Nút được làm nổi tuỳ theo có agent nào đang theo Live hay không.
  - **Versions:** dòng thời gian Live / Draft, Open (modal), Compare, Release / Release this.
  - **Usage:** bảng agent (chỉ nêu tên agent mình được dùng, các agent còn lại chỉ đếm), số run và số lỗi theo phiên bản, biểu đồ cột chồng theo ngày trong 30 ngày.
  - **Settings:** sửa thông tin, chọn icon; vùng xoá nói rõ điều gì xảy ra với các agent đang dùng.
- **So sánh** `/prompt-library/:id/compare?a=&b=`:
  - kiểu Unified (dùng `lineDiff`, có văn bản ẩn "Added:" / "Removed:" cho screen reader) hoặc Side by side (≥ 1024px);
  - liệt kê thay đổi của biến;
  - phát hành một trong hai bản ngay tại trang.
- **Backend:**
  - `GET /prompt-templates` nhận `scope`, `sort`, và trả thêm `org_name`, `drafts`, `used_by`, `runs_30d`, `live_variables` (một truy vấn, mỗi số đếm dùng index của nó);
  - thêm `GET /{id}/usage`;
  - danh mục cố định là `CATEGORIES` của Gallery cộng "other";
  - icon phải khớp `^i-lucide-…`;
  - migration `pl1c2a3t4e5g` ánh xạ danh mục cũ;
  - tạo một nháp cũng đưa prompt lên đầu danh sách.
- So sánh làm ở phía client (`lineDiff`). Chưa có endpoint `/compare`; sẽ thêm khi có API công khai (Q5).

**Kiểm thử:**
- `tests/test_prompt_library_pg.py`: 10 test.
- Đột biến 6/6 bị bắt (usage nêu tên agent của người khác, usage bỏ qua quyền xem, scope Mine, icon bất kỳ, đếm nháp, đếm agent đã xoá).
- E2E thao tác thật bằng tài khoản demo (`scratchpad/pl1_e2e.py`): tạo → sửa và phát hành → lưu nháp → Open → Compare → phát hành từ trang so sánh → Usage → Settings.
- axe sạch ở danh sách, trang tạo, cả 4 tab và trang so sánh (chỉ còn lỗi `list` của vùng toast).
- 390px không cuộn ngang ở cả 6 trang.
- Đã sửa luôn lỗi axe có từ trước trong `VariableEditor` (cấu trúc danh sách, nhãn công tắc).

### PL2 — xong (2026-10-21)

**Đã làm:**
- **Một chỗ duy nhất cho hướng dẫn của agent:**
  - trong Configuration, phần "Instructions" có hai lựa chọn: *Write here* | *Use from Library*;
  - thẻ `PromptLink` đứng riêng dưới nút Save đã bỏ;
  - khi đang dùng prompt từ Library, ô System Prompt ẩn đi.
- **Dùng prompt từ Library = 2 bước:**
  1. Hộp chọn có danh sách bên trái và văn bản Live bên phải. Chỉ hiện prompt hợp phạm vi của agent (agent của tổ chức chỉ thấy prompt của tổ chức), và ghi số giá trị cần điền.
  2. Điền giá trị rồi bấm "Use it". Chưa bấm thì agent chưa đổi gì; thiếu giá trị thì báo ngay tại ô, lần lượt từng biến.
- **Chọn phiên bản:** "Follows live (now vN)", hoặc ghim một bản đã phát hành. Khi đang ghim mà có bản mới hơn được phát hành, thẻ báo "vN is live" kèm nút Follow live.
  - Chỉ gửi giá trị của các biến có trong phiên bản đang áp dụng. Lỗi này do E2E phát hiện: ghim về bản cũ mà vẫn gửi giá trị `tone` thì bị 422.
- **"What the agent receives":** xem văn bản đã render ngay ở phía client.
- **Đổi về "Write here" khi đang liên kết** thì hỏi chọn một trong hai:
  - *Detach — chép văn bản của prompt vào agent* (`POST /agents/{id}/prompt/detach`);
  - *Quay về hướng dẫn cũ*.
- **"Save to Library"** (`POST /agents/{id}/prompt/save-to-library`): tạo prompt từ system prompt đã lưu của agent, rồi agent theo Live của prompt đó; có lưu phiên bản agent.
  - Agent của tổ chức thì chỉ owner/admin làm được, và prompt thuộc về tổ chức.
  - Agent cá nhân thì chỉ chủ agent làm được.
  - Nút bị tắt khi form còn sửa đổi chưa lưu.
- Bên trong form agent, thẻ không dùng `<form>` riêng, và phím Enter trong ô giá trị không lưu cả agent.
- Sau Detach, ô System Prompt hiện văn bản mới (trừ khi đang sửa dở).
- **"Test before saving"** của agent đang liên kết không gửi `system_prompt`. Câu chữ ở Auto-Optimize và Evals đã sửa cho đúng.
- Sửa thêm các lỗi axe có từ trước: nút toolbar không có nhãn trong `SystemPromptEditor`, tương phản của tab.

**Kiểm thử:**
- `test_prompt_library_pg.py`: 15 test.
- Toàn bộ backend: 1484 qua.
- Đột biến: 3 bị bắt (admin của tổ chức, ghi lịch sử, detach cần quyền quản lý). Đột biến "ai cũng lưu được agent cá nhân" là **tương đương**: agent cá nhân không chia sẻ được, nên người khác bị chặn bằng 404 từ trước; dòng kiểm tra chỉ là lớp phòng thủ thứ hai.
- E2E bằng tài khoản demo (`scratchpad/pl2_e2e.py`): Save to Library → Detach → chọn prompt → thiếu biến (`product`, rồi `tone`) → Use it → ghim v1 → xem văn bản → Save Agent mà liên kết vẫn giữ nguyên.
- axe sạch ở phần Instructions (cả hai chế độ) và hộp chọn.
- 390px không cuộn ngang.

### PL3 — xong (2026-10-21)

**Đã làm:**
- **Trình soạn thảo hai cột** (`components/prompt/Workbench.vue`), dùng ở `/prompt-library/new` và `/prompt-library/:id/edit?from=N`:
  - **bên trái:** văn bản prompt; "Insert variable" chèn tại con trỏ, có cả "New variable…"; "Show changes from vN" hiện diff ngay khi soạn;
  - **bên phải:** các tab Variables / Preview / Checks.
    - Variables: cảnh báo biến chưa khai báo hoặc thừa đặt ở đầu tab, kèm nút "Add them" / "Remove them".
    - Preview: render ngay ở phía client bằng giá trị mẫu hoặc giá trị mặc định.
    - Checks (§7.7): ✗ chặn biến chưa khai báo và khoá/token; ⚠ biến thừa, email/số điện thoại, prompt dài > 4.000 token; năm gợi ý "prompt tốt" theo chuẩn Official, chỉ gợi ý (Q9). Có `aria-live`.
  - Dưới 1024px, các tab nằm dưới editor.
- **Trang `/edit`:**
  - ô "What changed" bắt buộc khi có agent đang dùng;
  - câu nói rõ tác động;
  - nút được làm nổi tuỳ theo có agent theo Live hay không: *Save draft* / *Save and release*;
  - ⌘S / Ctrl+S lưu nháp;
  - hỏi khi rời trang, `beforeunload`;
  - **tự lưu bản tạm trong trình duyệt**, mở lại trang thì được đề nghị khôi phục.
  - "Save and release" khi đang có agent theo Live: lưu thành nháp, rồi mở **ReleaseModal** trên trang prompt (`?release=N`).
  - Trang sửa ngay tại chỗ trên trang prompt đã bỏ.
- **ReleaseModal** (§8.5), dùng ở trang prompt và trang so sánh:
  - "What changes": số agent theo Live, kèm tên (tối đa 5), số agent không có quyền xem, số agent đang ghim;
  - ghi chú phát hành, link "View the diff", biết khi nào là quay lại;
  - phát hành xong vẫn có Undo (toast).
- **Nháp:**
  - `POST /versions` mặc định là nháp (Q2);
  - thanh nháp có Edit draft, Compare, Release, Discard; dòng thời gian có nút Discard cho nháp.
- **Bỏ nháp:** `DELETE /versions/{n}`, chỉ áp cho nháp. Nháp được đánh dấu `discarded`: không hiện ra, không phát hành được, **số của nó không bao giờ dùng lại** (để kết quả test ở PL4 không bao giờ gắn nhầm phiên bản).
- **Chặn khoá / token trong prompt ở server:** `SECRET_IN_PROMPT` dùng mẫu `secret` của guardrails, kiểm cả nội dung lẫn giá trị mặc định của biến; áp cho cả tạo mới và phiên bản mới.
- Đã xoá `prompt/Editor.vue` (không còn dùng).

**Kiểm thử:**
- `test_prompt_release_pg.py`: 31 test.
- Toàn bộ backend: 1491 qua.
- Đột biến 6/6 bị bắt (phát hành mặc định, xoá thật thay vì đánh dấu, bỏ được bản đã phát hành, không kiểm khoá, bỏ qua giá trị mặc định, phát hành được bản đã bỏ).
- E2E bằng tài khoản demo (`scratchpad/pl3_e2e.py`):
  - tạo prompt bằng Workbench → liên kết agent → Edit;
  - dán khoá thì Save bị chặn; thiếu "What changed" cũng bị chặn;
  - Show changes; hỏi khi rời trang; khôi phục bản tạm; ⌘S lưu nháp;
  - Edit draft → Save and release → ReleaseModal nêu tên agent → Live v3 → Discard v2.
- axe sạch ở trang tạo (tab Checks), trang Edit và ReleaseModal.
- 390px không cuộn ngang.

### PL4a — xong (2026-10-21)

**Đã làm:**
- **Biến có kiểu** (§7.6): `type` = text | long_text | choice, `options` (2–20 lựa chọn khác nhau), `example`.
  - Giá trị mặc định của một choice phải nằm trong `options`.
  - Biến không phải choice thì `options` bị bỏ.
  - Render kiểm giá trị của choice (`VALUE_NOT_AN_OPTION`, kèm tên biến).
  - Phiên bản cũ không có `type` được coi là text.
- **Khác kế hoạch:** text vẫn nhận tối đa 5.000 ký tự (kế hoạch ghi 500), để không làm hỏng giá trị đã có của các agent.
- **Hash được chuẩn hoá** (bỏ khoá có giá trị `None`, bỏ `type` khi là "text"): cùng một văn bản và biến cho cùng một hash, dù được lưu trước hay sau khi có kiểu biến. Migration `pl4d2r3o4p5l` tính lại hash cho mọi phiên bản.
- **UI:**
  - mỗi biến là một thẻ: Name, Kind, Options (nhập dạng tag), Default (là ô chọn khi biến là choice), Example, Description, Required;
  - component `ValueInput` hiện ô nhập theo kiểu: một dòng, ô văn bản dài, hoặc ô chọn. Dùng ở thẻ liên kết của agent, Preview của Workbench và "Preview with values" (điền sẵn bằng ví dụ).
- **Dọn tàn dư (Q6):**
  - bỏ các cột `slug`, `is_public`, `clone_count`, `use_count`, `published_at` cùng 4 index công khai;
  - bỏ bộ đếm `use_count` sau mỗi run;
  - bỏ kiểm tra `SECRET_REFERENCE_IN_PUBLIC`;
  - bỏ type `MarketplacePrompt` ở frontend;
  - script `seed_prompt_library.py` được sửa theo schema mới.

**Kiểm thử:**
- Toàn bộ backend: 1500 qua.
- Đột biến 4/4 bị bắt (render không kiểm choice, choice chỉ có một lựa chọn, default nằm ngoài lựa chọn, hash giữ khoá `None`).
- E2E bằng tài khoản demo (`scratchpad/pl4a_e2e.py`): tạo prompt có biến Choice (friendly/formal) và Long text (có ví dụ) → Preview dùng giá trị ví dụ → liên kết agent bằng ô chọn và ô văn bản dài → giá trị lưu đúng.
- Choice chỉ có một lựa chọn thì lỗi hiện ngay tại ô Options.
- axe sạch.

### PL4b — xong (2026-10-21)

**Đã làm:**
- **`POST /prompt-templates/{id}/versions/{n}/test`:** với mỗi agent đang theo Live (tối đa 50) mà người bấm **có quyền quản lý** và đã có bộ eval, chạy bộ mới nhất của agent đó bằng văn bản phiên bản N, render với giá trị của chính agent.
  - Chạy qua `start_eval` sẵn có, nên tự có kiểm gói Pro/Business, credit, giới hạn tần suất và giới hạn số eval chạy cùng lúc.
  - Kết quả theo từng agent: started / no_tests / not_yours / would_stop (render hỏng) / error (kèm câu báo của Evals).
  - Bản nháp được đánh dấu `{"prompt": {"template_id", "version"}}`.
- **`GET …/versions/{n}/tests`:** eval mới nhất theo từng agent mình được dùng, kèm eval của agent như hiện tại để so sánh.
- **ReleaseModal có thêm phần "Tests":**
  - nút Test vN / Test again, tự cập nhật mỗi 5 giây khi đang chạy;
  - mỗi agent một dòng: "1/1 passed (now: …)", link tới tab Evals của agent;
  - có test hỏng thì **phải tick "I've looked at the failing test — release anyway"** mới phát hành được (chặn mềm).
- **Evals:** banner của một lần test như vậy ghi "A Prompt Library version tested — vN", có nút "Open the prompt" thay cho "Save these settings" (để không ghi văn bản đã render vào agent).

**Kiểm thử:**
- Toàn bộ backend: 1505 qua.
- Đột biến 5/5 bị bắt (chạy test trên agent không do mình quản lý, tính cả agent đang ghim, test mà không quản lý prompt, danh sách kết quả lẫn phiên bản, eval nháp vẫn chạy prompt đang liên kết).
- **Chạy thật với `gemini-3.5-flash-lite`:**
  - test v2: 1/1 đạt; câu trả lời "WELCOME to Heedpilot…" theo văn bản nháp;
  - bộ điều kiện cố ý sai: 0/1, và nút Release bị khoá cho tới khi tick xác nhận;
  - PX1–PX2 (`pending-llm-tests` §4) đều đạt.
- axe sạch.

**Để lại cho PL5 (chờ bạn quyết):** khối dùng chung (Q4), API render cho ứng dụng ngoài (Q5), Auto-Optimize cho prompt dùng chung, prompt Official đã cài nhận bản mới thành nháp.

### PL5 — mục 4 xong (2026-10-21): prompt từ Gallery nhận bản mới thành nháp

**Lỗ hổng trước đây:** `notify_installers` và `pending()` chỉ lấy những lượt cài là agent (join `Agent`), nên người đã cài một **prompt** từ Gallery không bao giờ biết có bản mới. Trên dev, tài khoản demo có 2 prompt Official vẫn ở v1, trong khi listing đã lên v2 (bản viết lại theo chuẩn ngày 2026-10-21).

**Đã làm** (`gallery/updates.offer_prompt_updates`):
- Khi listing prompt có phiên bản mới, mỗi lượt cài cũ hơn được thêm **một nháp** vào prompt của người cài.
  - Ghi chú phiên bản: "From the Gallery (slug vN): …".
  - Không bao giờ tự phát hành, nên agent không đổi.
  - Kèm thông báo "Update for your prompt …: … version N", nói rõ nháp là vN trong Prompt Library.
- **Bỏ qua khi:**
  - prompt đã xoá, đã tắt, hoặc không còn là của người cài;
  - prompt đã có đúng văn bản đó (lượt cài chỉ cần ghi lên phiên bản mới);
  - prompt đã đủ 3 nháp (sẽ đề nghị lại ở lần đồng bộ sau).
- Dùng cho cả ba nơi báo bản mới: đồng bộ Official, Gallery cộng đồng, admin duyệt.
- **Mỗi lần `sync_gallery`** còn bù cho những lượt cài đang chậm. Trên dev, 2 prompt của demo đã nhận nháp.

**Kiểm thử:**
- `test_gallery_pg.py`: thêm 5 test (41 test).
- Toàn bộ backend: 1510 qua.
- Đột biến 6/6 bị bắt (phát hành thay vì để nháp, không kiểm văn bản trùng, bỏ giới hạn nháp, đề nghị cho prompt đã tắt, không ghi phiên bản lượt cài, không bù khi đồng bộ).
- E2E bằng tài khoản demo (`scratchpad/pl5_e2e.py`): thông báo → thẻ ghi "Live v1 · 1 draft" → dòng thời gian ghi nguồn Gallery → Compare → ReleaseModal ("nothing changes for anyone") → Live v2.
- Nháp của "Plain-Language Rewrite" được giữ lại để bạn xem.

**PL5 còn lại** (khối dùng chung, API render, Auto-Optimize cho prompt dùng chung): để sau, theo đánh giá ngày 2026-10-21.
