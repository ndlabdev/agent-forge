# Prompt Library — kế hoạch cải tiến

> Created: 2026-10-21 · Trạng thái: **PLAN, chưa triển khai** — chờ các quyết định ở §11.
>
> Ký hiệu bằng chứng: **[code]** đọc trong code · **[dữ liệu]** DB dev · **[nguồn]** tài liệu bên ngoài (§12).

## 0. Tóm tắt

**Prompt Library dùng để làm gì:**
- Viết một system prompt **một lần** rồi dùng cho **nhiều agent**.
- Có biến `{{name}}` để mỗi agent điền giá trị riêng.
- Có phiên bản để theo dõi thay đổi.
- Trong tổ chức, owner và admin giữ prompt chuẩn của cả tổ chức (giọng thương hiệu, chính sách, quy trình), còn thành viên chỉ dùng.

**Hiện trạng:**
- Phần nền khá chắc:
  - phiên bản không đổi được;
  - render an toàn (không dùng template engine, thay biến một lượt);
  - phân quyền cá nhân / tổ chức;
  - cache khi chạy.
- Nhưng có **5 lỗi thật** (§2, P1–P5), trong đó 2 lỗi liên quan an toàn và phân quyền.
- Và **gần như không ai dùng**: DB dev có 13 prompt (phần lớn là seed) nhưng **0 agent liên kết** [dữ liệu].

**Lý do không ai dùng:**
- Liên kết một prompt vào agent là đặt cược mù:
  - mỗi lần sửa prompt thì **mọi agent liên kết đổi theo ngay**, không có bản nháp, không test, không biết agent nào bị ảnh hưởng;
  - không quay lại được phiên bản cũ.
- Agent liên kết thì bị cắt khỏi Evals và Auto-Optimize.
- Màn hình cấu hình agent có **hai prompt cùng lúc** — ô System Prompt và phần liên kết — mà chỉ một cái có tác dụng.

**Đề xuất — biến Library thành nơi quản lý prompt dùng chung một cách an toàn:**
1. **PL0** — sửa lỗi nền tảng.
2. **PL1** — một nguồn sự thật trong agent, và "Used by".
3. **PL2** — bản nháp và phát hành an toàn, quay lại được.
4. **PL3** — test trên chính các agent dùng prompt trước khi phát hành.
5. **PL4** — trình soạn thảo và biến tốt hơn.
6. **PL5** (sau) — khối dùng chung, Auto-Optimize cho prompt, API cho ứng dụng ngoài.

## 1. Hiện trạng [code]

| Thành phần | Ở đâu | Cách hoạt động |
|---|---|---|
| Dữ liệu | `models/prompt_template.py` | `prompt_templates` là phần đầu (tên, mô tả, danh mục, tags, `current_version`, người sở hữu cá nhân hoặc tổ chức). `prompt_template_versions` là bản chụp không đổi gồm `content`, `variables`, `content_hash`, `changelog`, `created_by`. Duy nhất theo (template, `content_hash`) |
| API | `api/v1/prompt_templates.py` | CRUD; `POST /versions` tạo bản mới và **chuyển ngay** `current_version`; `GET /versions` (100 bản); `POST /render` để xem trước. **Không có** khôi phục, so sánh, hay "đang được dùng ở đâu" |
| Render | `services/prompt_render.py` | Chỉ nhận `{{name}}` đã khai báo; thay một lượt; giá trị tối đa 5.000 ký tự; dành riêng `SECRET_*`. An toàn trước SSTI |
| Khi chạy | `core/engine.py:1571`, `services/prompt_resolver.py` | Agent có `prompt_template_id` thì lấy bản ghim (`prompt_version_pinned`) hoặc bản `current` (cache 5 phút; nội dung cache 24 giờ) rồi render với `prompt_template_values`. **Lỗi resolve thì lặng lẽ dùng `system_prompt` riêng của agent** |
| Liên kết | `api/v1/agents.py:431`, `components/agent/PromptLink.vue` | Kiểm tra người **đang sửa** có thấy prompt không; không kiểm tra phạm vi của **agent**. Lúc liên kết lưu `values = {}`. Không kiểm tra biến bắt buộc |
| Giao diện | `pages/prompt-library/*`, `components/prompt/*` | Danh sách và lọc; editor textarea phát hiện biến chưa khai báo hoặc thừa; xem trước; danh sách phiên bản (không diff, không khôi phục) |
| Liên quan | `core/optimize/service.py:76`, `eval/DraftBanner.vue` | Auto-Optimize **chặn** agent có liên kết; "Test before saving" chỉ cảnh báo |
| Đếm | `workers/tasks.py:1106` | `use_count` tăng mỗi run, ghi kiểu fire-and-forget. Không gắn với phiên bản, không biết agent nào |
| Tàn dư | cột `is_public`, `slug`, `clone_count`, `published_at` | Của marketplace prompt cũ (đã gỡ ở MK1d); index công khai vẫn còn |
| Test | `test_prompt_render.py` (20), `test_prompt_caching.py` (39), `test_org_prompts_pg.py` (3) | Render, cache và phân quyền cơ bản; **không có** test về phạm vi khi chạy, khôi phục, kiểm tra biến |

**Dữ liệu dev** [dữ liệu]:
- 13 prompt: 2 của tổ chức, 5 còn cờ public cũ; trung bình 1,4 phiên bản; dài trung bình 721 ký tự; 1,5 biến.
- **0 agent liên kết.**

## 2. Vấn đề tìm thấy

| # | Vấn đề | Bằng chứng | Mức |
|---|---|---|---|
| P1 | **Không quay lại được phiên bản cũ.** Không có endpoint khôi phục. Tạo lại bản cũ bằng nội dung y hệt bị chặn (`DUPLICATE_CONTENT`, vì `content_hash` duy nhất theo template). Lỡ đăng bản hỏng thì phải sửa tay | [code] `uq_prompt_versions_template_hash`, danh sách endpoint | **Cao** |
| P2 | **Đổi một chữ là mọi agent đổi theo ngay.** `POST /versions` chuyển `current_version` lập tức; mọi agent không ghim lấy bản mới trong tối đa 5 phút, không review, không test, không biết bao nhiêu agent bị ảnh hưởng. Với prompt của tổ chức đây là rủi ro vận hành | [code] `create_version`, `prompt_resolver` | **Cao** |
| P3 | **Sai phạm vi khi liên kết, và không kiểm lại khi chạy.** Agent của tổ chức liên kết được prompt **cá nhân** của người đang sửa (người khác chạy agent đó dùng prompt của một cá nhân, mà cá nhân ấy sửa hay xoá lúc nào cũng được). Agent cá nhân liên kết prompt của tổ chức thì **vẫn chạy prompt đó sau khi người ấy rời tổ chức**, vì resolver không kiểm quyền. Ngược với luật knowledge base (ORG_PLAN F18) | [code] `agents.py:431` dùng `visible_templates(current_user)`; resolver lấy theo id | **Cao** (an toàn, lộ prompt của tổ chức) |
| P4 | **Lặng lẽ chạy bằng prompt khác.** Template bị xoá, tắt, hay ghim một phiên bản không tồn tại thì engine **âm thầm** dùng `system_prompt` riêng của agent — có thể là prompt cũ từ trước khi liên kết, khác hẳn. Người dùng không được báo | [code] `engine.py` nhánh `PromptResolveError` | **Cao** |
| P5 | **Lỗi biến chỉ lộ ra khi chạy.** Liên kết lưu `values = {}`; prompt có biến bắt buộc thì mọi run **hỏng** ("Prompt template render failed") cho tới khi điền. Lúc lưu không kiểm tra | [code] `PromptLink.vue` `pickTemplate`, `agents.py` | Trung bình |
| P6 | **Hai prompt trên một màn hình.** Tab Config hiện ô System Prompt (không còn tác dụng khi đã liên kết) và phần Prompt Library. Sửa nhầm ô không thấy gì thay đổi | [code] `agents/[id].vue:371–388` | Trung bình |
| P7 | **Bị cắt khỏi vòng cải thiện.** Auto-Optimize chặn agent có liên kết; Evals không test được một phiên bản prompt cho các agent dùng nó | [code] `optimize/service.py:76`, `DraftBanner.vue:33` | Trung bình |
| P8 | **Không truy được.** Run không ghi dùng prompt nào, phiên bản nào (chỉ có trong log). Không đo được phiên bản nào tốt hơn | [code] `models/run.py` | Trung bình |
| P9 | **Chỉ sửa biến cũng bị chặn.** Nội dung giữ nguyên, chỉ đổi biến (ví dụ thêm mặc định) thì báo `DUPLICATE_CONTENT` vì hash chỉ tính nội dung | [code] `content_hash(body.content)` | Thấp |
| P10 | **Không so sánh phiên bản**, không biết "đang được dùng ở đâu", `use_count` chỉ là con số gộp không có ý nghĩa | [code], [dữ liệu] 5.745 lượt từ seed | Thấp |
| P11 | **Biến chỉ là chuỗi**: không có lựa chọn (enum) hay văn bản dài; người điền không biết giá trị hợp lệ | [code] `PromptVariable` | Thấp |
| P12 | **Tàn dư marketplace cũ**: cột và index `is_public`, `slug`, `clone_count` | [code] | Thấp (dọn) |

**Đã kiểm, không phải vấn đề:**
- Render an toàn: không đệ quy, không có template engine.
- `SECRET_*` được dành riêng.
- Sửa metadata có khoá dòng.
- Cache được làm mới khi có phiên bản mới.
- Thành viên đã rời tổ chức không sửa được prompt của tổ chức (đã có test).

## 3. Bài học từ thị trường [nguồn]

- **Langfuse:**
  - mỗi phiên bản có số;
  - **nhãn** (`production`, `staging`) quyết định bản nào được dùng;
  - **quay lại = chuyển nhãn về bản cũ**;
  - mỗi lần gọi model **gắn với phiên bản prompt**, nên xem được chi phí, độ trễ và điểm theo từng phiên bản.
- **PromptLayer:**
  - registry có nhãn phát hành;
  - **nhãn quan trọng có thể bắt buộc duyệt**;
  - xem log, phân tích và eval ngay trên trang prompt;
  - A/B bằng cách chia lưu lượng theo nhãn.
- **OpenAI (Prompts):**
  - prompt là đối tượng lâu dài, có phiên bản và biến `{{…}}`;
  - mặc định dùng bản mới nhất trừ khi đổi;
  - gọi bằng id + version + variables.
- **Anthropic Console:**
  - tab **Evaluate**: bộ test cho các biến (nhập tay, CSV, hoặc tự sinh);
  - chạy cả bộ, **so sánh đầu ra hai phiên bản cạnh nhau**, chấm điểm 1–5;
  - "prompt improver" giữ nguyên biến.

→ **Kết luận:** các sản phẩm đi trước đều tách **"viết bản mới"** khỏi **"đưa bản mới vào dùng"**, cho **quay lại một chạm**, và **gắn mỗi lần chạy với phiên bản** để đo. Library của mình đang gộp viết với phát hành, không quay lại được, và không đo được.

**Không làm, theo quyết định trước đây của bạn:**
- **A/B chia lưu lượng nhiều phiên bản** (đã gỡ ngày 2026-10-14, thay bằng "Test before saving").
- **Tab Playground** (đã gỡ ngày 2026-10-13).
- Thay vào đó, việc thử dùng **Evals sẵn có** (§5.4).

## 4. Định hướng

1. **Hai trạng thái rõ ràng cho mỗi phiên bản:**
   - **Nháp** (draft): đã lưu, chưa ai dùng.
   - **Live**: bản các agent "theo bản live" đang dùng.
   - Quay lại = chọn một bản cũ làm Live.
   - Agent vẫn có thể **ghim** một phiên bản cố định.
2. **Một nguồn sự thật trong agent:**
   - đã liên kết thì ô System Prompt nhường chỗ cho prompt đã render (chỉ đọc), form biến và các nút "Sửa trong Library" / "Tách ra (chép vào agent)";
   - tách ra thì nội dung đã render thành prompt riêng của agent.
3. **Biết mình đang ảnh hưởng ai:** trang prompt hiện **Used by** — agent nào, theo Live hay ghim bản nào, số run 30 ngày theo từng phiên bản.
4. **Test trước khi phát hành:** chạy bộ eval của các agent dùng prompt với **bản nháp** (dùng lại cơ chế "Test before saving" của Evals), so với bản Live, rồi mới phát hành.
5. **Không bao giờ âm thầm:** prompt không dùng được (đã xoá, tắt, hết quyền, thiếu biến) thì run **dừng với lý do rõ ràng** và người sở hữu được thông báo — không lặng lẽ chạy prompt khác.
6. **Phạm vi như knowledge base:** agent của tổ chức chỉ dùng prompt của tổ chức; agent cá nhân dùng prompt của chính mình hoặc của tổ chức mình đang ở trong; kiểm cả lúc liên kết lẫn lúc chạy.

## 5. Thiết kế

### 5.1 Phiên bản: nháp, Live, quay lại (P1, P2, P9)

- `prompt_template_versions.status`: `draft` | `released` (đã từng Live). `prompt_templates.current_version` vẫn là bản **Live**.
- `POST /versions` tạo **nháp** theo mặc định (chờ Q2). Thêm:
  - `POST /versions/{n}/release`: chọn làm Live. Dùng được cho bản cũ, nên quay lại chỉ là release một bản trước đó.
  - `DELETE /versions/{n}`: chỉ xoá được nháp chưa từng Live.
- Hash tính trên **nội dung + biến**, nên đổi riêng biến cũng tạo được phiên bản (P9). Vẫn chặn tạo bản trùng với một **nháp đang mở**.
- Release thì xoá cache `prompt:current`, ghi audit, và thông báo cho chủ các agent đang theo Live (nếu không phải chính mình).
- Agent ghim một phiên bản đã bị xoá: không xảy ra, vì chỉ nháp chưa Live mới xoá được.

### 5.2 Phạm vi và lúc chạy (P3, P4, P5)

**Lúc liên kết:**
- Prompt phải nằm trong **phạm vi của agent** (`org_scope.usable(PromptTemplate, Scope.of_run(agent.user_id, agent.org_id))`, giống knowledge base). Nếu không: 422 `PROMPT_OUT_OF_SCOPE`.
- Phiên bản ghim phải tồn tại.
- Giá trị biến phải đủ (render thử). Nếu không: 422 kèm tên biến thiếu.

**Lúc chạy** (`prompt_resolver.resolve` nhận thêm `agent`):
- Kiểm lại phạm vi.
- Không dùng được thì run **dừng** với lỗi rõ ràng (`PROMPT_UNAVAILABLE: <tên>, <lý do>`) và gửi thông báo cho chủ agent (chờ Q1; hiện tại lặng lẽ fallback).

**Ghi vào run:** `runs.prompt_template_id` và `runs.prompt_version` (migration), hiện trong trang run ("Prompt: Brand voice v4").

### 5.3 Agent: một nguồn sự thật (P6)

Khi đã liên kết, tab Config thay ô System Prompt bằng thẻ "Prompt từ Library", gồm:
- tên prompt, theo Live hay ghim bản nào;
- **prompt sau khi render** (chỉ đọc, thu gọn được);
- form biến có kiểm tra (P5);
- các nút "Sửa trong Library", "Đổi phiên bản" và **"Tách ra"**. "Tách ra" chép nội dung đã render vào `system_prompt` của agent rồi bỏ liên kết, có xác nhận.

**Liên kết** từ trang agent (chọn prompt) hoặc từ trang prompt ("Dùng trong agent…"):
- hỏi giá trị biến **trước** khi lưu;
- `system_prompt` riêng của agent được giữ làm bản sao lưu, để "Tách ra" và lịch sử phiên bản agent rõ ràng.

### 5.4 Test trước khi phát hành (P7)

Trên một bản nháp, nút **"Test trên các agent dùng nó"**:
- Với mỗi agent đang theo Live và có bộ eval, chạy bộ eval đó với **system prompt = bản nháp đã render bằng giá trị của chính agent** (dùng lại `EvalRunCreate.draft`, đã có).
- Kết quả theo từng agent: đạt / hỏng so với lần chạy gần nhất trên bản Live (regression của Evals).
- **Cần sửa engine:** hiện agent có liên kết thì engine luôn lấy prompt từ template, nên `system_prompt` trong eval draft bị bỏ qua (vì vậy `DraftBanner` mới cảnh báo `promptLinked`). Run của eval có bản nháp phải ưu tiên bản nháp hơn template. Chỉ áp dụng cho run `origin = eval`, và có test riêng.
- Tốn credit như eval thường; chỉ gói Pro và Business.
- Agent không có bộ eval: ghi "Không có test" kèm nút tạo bộ test.

**Phát hành:**
- Hiện tóm tắt tác động: N agent theo Live sẽ đổi, M agent ghim không đổi, X agent đã test (đạt / hỏng).
- Có test hỏng thì phải xác nhận lần nữa.

### 5.5 Trình soạn thảo và biến (P10, P11)

- **So sánh** hai phiên bản bất kỳ (dùng lại `lineDiff`), có nút "Khôi phục bản này" (= release).
- **Biến có kiểu**:
  - `text` (một dòng);
  - `long_text` (nhiều dòng);
  - `choice` (danh sách lựa chọn — tránh giá trị lạ).

  Mỗi biến có thêm `description` và `example`. Form điền biến hiện đúng kiểu.
- Editor:
  - chèn biến từ danh sách;
  - tô đậm `{{biến}}`;
  - cảnh báo biến thiếu hoặc thừa ngay khi gõ (đã có, đưa lên trên);
  - đếm token.
- **Used by** và số run 30 ngày theo phiên bản (từ `runs.prompt_version`) thay cho `use_count`.

### 5.6 Sau (PL5) — chưa làm trong đợt này

- **Khối dùng chung** `{{> block:brand-voice}}`: một prompt nhúng prompt khác (chỉ một cấp, cùng phạm vi, render trước). Giá trị cao cho tổ chức có quy định chung, nhưng thêm độ phức tạp (vòng lặp, quyền, cache) → Q4.
- **Auto-Optimize cho prompt dùng chung**: kết quả thành một **bản nháp** của template, rồi phải qua bước test §5.4 trên mọi agent dùng nó (tránh tối ưu cho một agent mà làm hỏng agent khác).
- **API cho ứng dụng ngoài**: `GET /v1/prompts/{id}/render?version=…` bằng API key, giống OpenAI và Langfuse → Q5.
- **Gallery**: prompt Official đã cài nhận phiên bản mới thành **một bản nháp trong Library** thay vì một bản sao mới (nối với MK3).

## 6. Dữ liệu và API (phác thảo)

**Migration:**
- `prompt_template_versions.status` (mặc định `released` cho dữ liệu cũ).
- Bỏ unique `uq_prompt_versions_template_hash`, thay bằng hash của nội dung + biến; chặn trùng trong code.
- `runs.prompt_template_id` (FK SET NULL) và `runs.prompt_version`; index `(prompt_template_id, created_at)`.
- (Chờ Q6) bỏ `is_public`, `slug`, `clone_count`, `published_at`, `use_count` và các index công khai.

**API mới:**
- `POST /prompt-templates/{id}/versions/{n}/release`
- `DELETE /prompt-templates/{id}/versions/{n}` (chỉ nháp)
- `GET /prompt-templates/{id}/diff?from=&to=`
- `GET /prompt-templates/{id}/usage` — agent dùng nó, chế độ (Live / ghim), số run 30 ngày theo phiên bản
- `POST /prompt-templates/{id}/versions/{n}/test` — mở các eval run của §5.4; trả về id từng run
- `POST /agents/{id}/prompt/detach`

**Sửa:**
- `POST /versions` → tạo nháp (Q2).
- Agent update kiểm phạm vi, phiên bản ghim và biến.
- Resolver kiểm phạm vi.
- Run ghi phiên bản.

## 7. An toàn

| Đe doạ | Lớp chặn |
|---|---|
| Agent của tổ chức chạy prompt cá nhân của một người (người đó sửa hay xoá được) | Kiểm phạm vi lúc liên kết và lúc chạy (P3) |
| Người rời tổ chức vẫn chạy được prompt của tổ chức qua agent cá nhân | Kiểm phạm vi lúc chạy |
| Một lần sửa làm hỏng mọi agent | Nháp, Live, test trước khi phát hành, quay lại một chạm, thông báo |
| Chạy nhầm prompt mà không ai biết | Không fallback âm thầm; run ghi phiên bản |
| Template injection / SSTI | Giữ nguyên render hiện tại (không engine, thay một lượt); biến `choice` hạn chế giá trị |
| Lộ secret qua biến | Giữ luật `SECRET_*` dành riêng; quét `find_pii` (khoá) khi lưu phiên bản và cảnh báo |

## 8. Giai đoạn

| GĐ | Nội dung | Ước lượng | Cổng |
|---|---|---|---|
| **PL0 — sửa lỗi nền** | Phạm vi khi liên kết và khi chạy (P3); không fallback âm thầm (P4, theo Q1); kiểm biến và phiên bản ghim khi lưu (P5); hash nội dung + biến (P9); run ghi prompt và phiên bản (P8); endpoint release để quay lại (P1, tối thiểu) | ~1 ngày | Test Postgres cho từng điểm; đột biến; rà soát bảo mật |
| **PL1 — một nguồn sự thật, Used by** | Thẻ "Prompt từ Library" trong Config; Tách ra; liên kết hỏi biến trước; trang prompt: Used by, so sánh, khôi phục | ~1,5 ngày | E2E trên trình duyệt (liên kết → chạy → đổi bản → tách); axe |
| **PL2 — nháp và phát hành** | Trạng thái draft / released; release và tóm tắt tác động; thông báo khi Live đổi; xoá nháp | ~1 ngày | Test; E2E |
| **PL3 — test trước khi phát hành** | §5.4 dùng lại eval draft; kết quả theo agent; chặn mềm khi hỏng | ~1,5 ngày | Test; E2E; chạy thật khi có quota |
| **PL4 — editor và biến** | Biến có kiểu; editor; số liệu theo phiên bản thay `use_count`; dọn tàn dư (Q6) | ~1 ngày | Test; axe |
| PL5 — sau | Khối dùng chung; Auto-Optimize cho prompt; API ngoài; nối Gallery | — | Khi bạn quyết |

## 9. Kiểm thử

**PL0:**
- Agent của tổ chức liên kết prompt cá nhân → 422.
- Rời tổ chức → run của agent cá nhân dùng prompt tổ chức thì dừng với `PROMPT_UNAVAILABLE`, không chạy prompt.
- Ghim bản không tồn tại → 422.
- Thiếu biến bắt buộc → 422 lúc lưu.
- Xoá template → run dừng rõ ràng và có thông báo.
- Đổi riêng biến → được tạo phiên bản.
- Release bản cũ → agent theo Live dùng lại bản cũ (cache được làm mới).
- Run ghi `prompt_version`.

**PL1–PL4:**
- Trên giao diện thật: liên kết (hỏi biến) → chạy → trang run hiện "Prompt v2" → tạo nháp → so sánh → test trên agent → phát hành → quay lại → tách.
- Đột biến cho mỗi luật phạm vi và cho bước "không fallback".

**Chạy thật** (khi có quota):
- Một prompt tổ chức dùng cho 2 agent có bộ eval.
- Nháp làm hỏng một test → bước phát hành cảnh báo đúng.

## 10. Không làm, và vì sao

- **A/B chia lưu lượng** giữa các phiên bản: bạn đã bỏ A/B (2026-10-14); "test trước khi phát hành" (§5.4) trả lời câu hỏi "bản mới có tốt hơn không" mà không đổi traffic thật.
- **Tab Playground** riêng: đã bỏ theo quyết định của bạn (2026-10-13); việc thử đi qua Evals và Run của agent.
- **Template engine có điều kiện / vòng lặp** (Jinja…): rủi ro SSTI; biến `choice` và khối dùng chung (PL5) đủ cho nhu cầu thật.

## 11. Cần bạn quyết định

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q1 | Prompt liên kết không dùng được (xoá, tắt, hết quyền) lúc chạy: **dừng run và báo**, hay vẫn fallback sang prompt riêng của agent? | **Dừng và báo**: chạy prompt khác mà không ai biết nguy hiểm hơn một run lỗi |
| Q2 | Phiên bản mới **mặc định là nháp** (phải bấm Phát hành), hay vẫn Live ngay như hiện nay? | **Nháp mặc định**; prompt cá nhân chưa agent nào dùng thì phát hành luôn (không ai bị ảnh hưởng) |
| Q3 | Cấm agent của tổ chức dùng prompt cá nhân? | **Cấm** (giống luật knowledge base F18). Muốn dùng thì owner hoặc admin chuyển prompt vào tổ chức |
| Q4 | Khối dùng chung `{{> block:…}}` làm ngay hay sau? | **Sau** (PL5): làm phần an toàn và đo lường trước |
| Q5 | API render prompt cho ứng dụng ngoài? | **Sau**, khi có người dùng hỏi |
| Q6 | Xoá cột tàn dư của marketplace prompt cũ (`is_public`, `slug`, `clone_count`, `published_at`, `use_count`)? Dữ liệu trong đó sẽ mất | **Xoá ở PL4**; `use_count` thay bằng số liệu từ run. Hoặc giữ nếu bạn muốn lưu |

## 12. Nguồn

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
