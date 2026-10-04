# Deep Research — phân tích & thiết kế

> Trạng thái: **Giai đoạn 1–3 ✅ đã triển khai** · Cập nhật: 2026-10-04 · Thuộc [NEXT_GEN_FEATURES](../NEXT_GEN_FEATURES.md) #1

## 1. Mục tiêu

Một câu hỏi lớn → báo cáo dài, có cấu trúc, **mỗi nhận định có trích dẫn `[S#]` tới nguồn thật**
(web và tài liệu nội bộ trong Knowledge Base), chạy nền vài phút, theo dõi được tiến độ, xong thì
thông báo. Không bịa nguồn, không bịa số liệu, nói rõ chỗ các nguồn mâu thuẫn hoặc thiếu dữ liệu.

## 2. Các hệ thống tham chiếu đang làm thế nào

| Hệ thống | Điểm đáng học |
|---|---|
| **OpenAI Deep Research** | Hỏi lại để làm rõ phạm vi trước khi chạy; duyệt web lặp nhiều vòng; 5–30 phút; trích dẫn từng câu. |
| **Gemini Deep Research** | Cho người dùng **xem / sửa kế hoạch nghiên cứu** trước khi chạy; đọc hàng trăm trang; xuất ra Docs. |
| **Anthropic — multi-agent research** (bài engineering 2025) | Mô hình **orchestrator–worker**: agent chính lập kế hoạch, sinh nhiều sub-agent chạy **song song**, mỗi sub-agent có context riêng rồi **nén** kết quả; "tìm rộng trước, hẹp sau"; **điều chỉnh công sức theo độ phức tạp**; một lượt **kiểm tra trích dẫn** riêng ở cuối; chạy song song giảm thời gian tới ~90%; lượng token dùng giải thích phần lớn chênh lệch chất lượng. |
| **open_deep_research** (LangChain) | Ba pha: **scope** (làm rõ + brief) → **research** (supervisor + researcher song song, kết quả được nén) → **write** (viết báo cáo một lượt từ ghi chú). |
| **STORM** (Stanford) | Đặt câu hỏi từ nhiều góc nhìn, **dàn ý trước**, viết từng phần sau. |

**Kết luận thiết kế:** pipeline có điều phối (không phải một vòng agent tự do) — lập brief → chia câu hỏi
con → researcher song song (tìm → chọn nguồn → đọc → trích ghi chú có nguồn) → phản tư tìm lỗ hổng
(lặp theo độ sâu) → dàn ý → viết từng phần chỉ từ ghi chú → kiểm tra trích dẫn → báo cáo.
Pipeline có điều phối cho phép **giới hạn chi phí / thời gian chính xác**, chạy song song, đo lường từng
pha và kiểm thử được — điều một vòng agent tự do khó bảo đảm.

## 3. Hạn chế đã đo trên hệ thống hiện tại

| Hạn chế | Đo được | Cách xử lý |
|---|---|---|
| Tìm kiếm miễn phí (`ddgs`) bị chặn khi gọi dồn | Từ mạng docker: brave / mojeek / yahoo / google / wikipedia **lỗi 100%**; duckduckgo ~50%, bing một phần; gọi song song (kể cả `auto` của ddgs) → **mọi truy vấn bị từ chối** sau truy vấn đầu | Tuần tự hoá toàn process, giãn cách ≥ 1s, luân phiên duckduckgo ↔ bing có nghỉ; luôn có truy vấn tiếng Anh. **Production nên dùng Tavily / Brave** (đã hỗ trợ, `RESEARCH_SEARCH_PROVIDER`). |
| Google Search grounding của Gemini | **429** trên key free tier | Không dùng làm mặc định; để làm hướng mở rộng khi có key trả phí. |
| Free tier Gemini ~15 request/phút | Đã gặp khi rerank / contextualize | Giới hạn song song cho LLM + retry backoff khi 429; chế độ `quick` vừa quota free. |
| Trích nội dung trang bằng BeautifulSoup | Lấy cả menu / quảng cáo khi trang không có `<main>` | `trafilatura` (trích nội dung chính, chuẩn trong RAG) với fallback BeautifulSoup; hỗ trợ PDF. |
| Nội dung web có thể chứa prompt injection | — | Nội dung trang chỉ đi vào bước trích ghi chú (được đánh dấu là dữ liệu không tin cậy); bước viết chỉ thấy ghi chú. |
| Run thường timeout 120s | — | Research có deadline riêng (`RESEARCH_MAX_SECONDS`, mặc định 20 phút), nằm trong giới hạn Celery 3300s. |

## 4. Kiến trúc

**Research là một chế độ của Run** (`runs.mode = "research"`), không phải hệ thống riêng → dùng lại trang
run, live stream WebSocket, credit reservation / refund, thông báo, thẻ Sources, file đính kèm, xoá / dọn
file, export.

```
Run tab: [x] Deep research · depth = quick | standard | deep
        │
POST /agents/{id}/run {task, mode:"research", research:{depth}}
        │  preflight: plan có cho phép depth này? đủ credit (model credit × hệ số depth)?
        ▼
Celery run_agent → _execute_inner → mode == research → ResearchPipeline.run()
        │
  1. Brief     (smart model)  mục tiêu, câu hỏi con (theo depth), ngôn ngữ báo cáo
  2. Research  song song từng câu hỏi con:
        truy vấn → tìm kiếm → chọn nguồn (fast model) → đọc trang (fetch + trafilatura)
        → trích ghi chú có nguồn S# (fast model) · + Knowledge Base của agent (hybrid + rerank)
  3. Reflect   (smart) lỗ hổng / mâu thuẫn → truy vấn bổ sung → quay lại 2   (0 / 1 / 2 vòng)
  4. Outline   (smart) các phần của báo cáo
  5. Write     (smart) viết từng phần chỉ từ ghi chú, trích [S#] → tóm tắt điều hành
  6. Verify    bỏ trích dẫn không tồn tại; danh sách nguồn; báo cáo .md đính kèm
        │
  run.result = báo cáo · run.sources = nguồn được trích · run.steps = từng pha (truy vấn, trang đã đọc)
  sự kiện live: research_progress {phase, message, counts}
```

**Mô hình:** "smart" = model của agent (key BYOK của người dùng nếu có) cho brief / phản tư / dàn ý / viết;
"fast" = `RESEARCH_FAST_MODEL` (mặc định `gemini-3.5-flash-lite`, key nền tảng) cho chọn nguồn và trích
ghi chú — phần tốn token nhất.

## 5. Độ sâu, giới hạn, chi phí

| | quick | standard | deep |
|---|---|---|---|
| Câu hỏi con | ≤ 3 | ≤ 5 | ≤ 7 |
| Truy vấn / câu hỏi con | 2 | 3 | 3 |
| Trang đọc / câu hỏi con | 3 | 4 | 6 |
| Vòng phản tư | 0 | 1 | 2 |
| Độ dài báo cáo | ~800–1.200 từ | ~1.500–2.500 | ~3.000–5.000 |
| Credit (× credit của model) | ×5 | ×12 | ×25 |
| Gói được dùng | Free, Pro, Business | Pro, Business | Business |

- Credit giữ chỗ lúc bắt đầu, hoàn lại nếu lỗi / timeout (như run thường); BYOK không trừ credit.
- `run.total_cost` = tổng chi phí ước tính của mọi lệnh gọi LLM trong pipeline.

## 6. Chất lượng & an toàn

- Chỉ trích dẫn nguồn đã đọc thật; marker `[S#]` không tồn tại bị loại ở bước verify.
- Ghi chú giữ số liệu / trích dẫn nguyên văn ngắn + nguồn; báo cáo nêu rõ mâu thuẫn giữa các nguồn.
- Đa dạng nguồn: bỏ trùng URL, tối đa 2 trang / domain / câu hỏi con; ưu tiên nguồn gốc / chính thức / mới.
- Ngày hiện tại được đưa vào prompt (câu hỏi thời sự).
- Fetch qua SSRF guard (chặn IP nội bộ, pin DNS), giới hạn 5 MB / trang, chỉ HTML / text / PDF.
- Nội dung web không bao giờ đi thẳng vào bước viết (chống prompt injection).

## 7. Kết quả đo (Giai đoạn 1, Gemini 3.5 Flash-Lite free tier, tìm kiếm `ddgs`)

| | quick (Pro) | standard (Business) |
|---|---|---|
| Câu hỏi | So sánh pgvector và Qdrant cho startup SaaS 2026 (tiếng Việt) | Kỹ thuật giảm hallucination trong RAG 2026 |
| Thời gian | 85 s | 240 s |
| Lệnh gọi LLM / token | 12 / 28k | 30 / 70k |
| Chi phí provider | $0.020 | $0.039 |
| Credit | 5 | 12 |
| Tìm kiếm / trang đọc / lỗi | 6 / 6 / 2 (403) | 14 / 19 / 2 (403) |
| Nguồn / được trích | 4 / 4 | 16 / 15 |
| Vòng phản tư | — | 1 (tìm ra câu hỏi con thiếu số liệu → +4 nguồn) |

**Với Tavily** (gói Free, cùng câu hỏi quick): 32 s · 18 lệnh gọi LLM / 48k token · $0.029 · 6 tìm kiếm ·
9 trang đọc, 0 lỗi · 7 nguồn được trích · 64 ghi chú — nhanh gấp ~2.6 lần và gần gấp đôi số nguồn so với
`ddgs`. Từ đây Tavily là cấu hình khuyến nghị (`RESEARCH_SEARCH_PROVIDER=tavily`).

Lỗi đã phát hiện khi chạy thật và đã sửa: tìm kiếm bị chặn khi gọi song song (→ tuần tự + giãn cách);
trang bị 403 làm thiếu nguồn (→ đọc bù từ ứng viên dự phòng, bỏ qua domain đã chặn bot); model lặp lại
tiêu đề mục (→ hậu xử lý phần thân); với Tavily (nhanh hơn) các lệnh gọi Gemini dồn lại, nhiều 429 cùng lúc
làm circuit breaker mở và run thất bại (→ một 429 tạm dừng mọi lệnh gọi của model đó, circuit đang mở thì
chờ hết rồi thử lại); ở DEBUG SSRF guard cho phép IP nội bộ (→ fetch web luôn chỉ cho IP công khai).

## 8. Giai đoạn 2 — xem / sửa kế hoạch, hỏi lại, Deep Research trong Chat

**Xem và sửa kế hoạch trước khi chạy (kiểu Gemini) + câu hỏi làm rõ (kiểu OpenAI), gộp làm một bước:**

```
Run tab: [Review plan] ─► POST /agents/{id}/research/plan {task, depth, answers?}
                          1 lệnh gọi LLM (~3 s) · không tạo run · không giữ credit · có rate limit
                          ◄─ plan {title, objective, subquestions[{question, queries}],
                                   clarifications[{question, assumption}]} + limits + credits
         người dùng: trả lời câu hỏi (tuỳ chọn) → [Update plan] (lập lại, 1 lệnh gọi)
                     sửa tiêu đề / mục tiêu / câu hỏi con / truy vấn (trong giới hạn của depth)
         [Start research] ─► POST /agents/{id}/run {mode: research, research: {depth, plan, answers}}
                          server kiểm tra lại plan theo giới hạn depth (422 RESEARCH_PLAN_INVALID)
                          pipeline dùng plan nguyên vẹn → KHÔNG lập kế hoạch lại (tiết kiệm 1 lệnh gọi)
                          câu trả lời đi kèm mục tiêu → bước trích ghi chú và viết đều tôn trọng
[Start now] vẫn có: lập kế hoạch + chạy trong một lần, giả định được ghi ở bước "Planning".
```

- **Câu hỏi làm rõ = các lựa chọn diễn giải đã đưa ra**, mỗi câu kèm giả định. Ban đầu prompt chỉ hỏi
  "khi mơ hồ" và Flash-Lite **không hỏi gì** với câu xe điện (tự gộp ô tô + xe máy); prompt hiện tại yêu cầu
  nêu các lựa chọn quan trọng với câu hỏi rộng → hỏi đúng "ô tô hay cả xe máy?". Đo lại: trả lời
  "chỉ ô tô điện" → mọi câu hỏi con / truy vấn đổi sang ô tô; báo cáo 26 lần "ô tô", "xe máy" chỉ còn
  trong chỗ nguồn tự định nghĩa ("150.000 cổng sạc cho ô tô và xe máy").
- **Giới hạn**: kế hoạch sửa tay không được vượt số câu hỏi con / truy vấn của depth — giá của depth dựa
  trên các giới hạn đó; kiểm tra lúc tạo run và lần nữa lúc chạy (JSON đã lưu).

**Deep Research trong Chat:** nút 🔭 trong ô nhập + chọn depth. Lượt research dùng **ngữ cảnh hội thoại**
(6 lượt gần nhất) để hiểu "nghiên cứu kỹ mẫu xe này" — đo thật: "mẫu xe này" được hiểu là VinFast VF 6 từ
tin nhắn trước. Báo cáo là tin nhắn trả lời (chip nguồn + file .md); tiến độ từng pha hiện trong khung
đang trả lời. Không nhận file đính kèm (422 `RESEARCH_NO_ATTACHMENTS`). Không có bước duyệt kế hoạch trong
chat — hội thoại đóng vai trò làm rõ. Task chat được nâng giới hạn thời gian (600 s → 3300 s) — trước đó
một research dài trong chat sẽ bị Celery giết giữa chừng.

**Đo thật (Flash-Lite free tier + Tavily):** lập kế hoạch 2.6 s, 0 credit, 0 run; chạy từ kế hoạch đã duyệt
22–34 s, 5 credit, bước Planning 0 token; lượt research trong chat 39 s, 7 nguồn.

**Đã biết, ngoài phạm vi:** lượt chat *thường* (không research) bị 429 khi quota free tier vừa bị research
dùng hết — engine chat thường không chờ hết rate limit như research (hành vi có từ trước; credit được hoàn).

## 9. Giai đoạn 3 — tool cho agent / workflow, PDF, chấm chất lượng

**`deep_research` thành tool** (`app/tools/deep_research.py`): agent tự gọi giữa chừng một task. Chạy như
`delegate_to_agent`: một **run con** mode research, inline, có credit riêng (× hệ số độ sâu), hiện trong cây run.
Agent chỉ nhận **phần tóm tắt + danh sách nguồn** (không cả báo cáo — tránh tràn context), và các nguồn được
**đăng ký vào citation registry của run cha** với id của run cha → câu trả lời cuối trích `[S#]` được, lưu vào
`run.sources`. Tối đa 2 research / task; deadline của run cha được nới thêm `RESEARCH_MAX_SECONDS + 240` khi
agent có tool này.

**Gói được kiểm tra ở một chỗ khi run bắt đầu** (`_prepare_new_run`), không chỉ ở API — research còn được tạo
bởi tool, bước workflow và eval. Đo thật: user Free nhờ tool chạy `standard` → run con bị từ chối
(`RESEARCH_DEPTH_NOT_ALLOWED`), agent tự chuyển sang `quick` và vẫn trả lời.

**Bước workflow research:** bước agent có `research: {depth}` → kết quả của bước là báo cáo; bước sau dùng
`{{step_1.result}}` như mọi bước. UI: "Mode" của bước agent.

**Xuất PDF:** `GET /runs/{id}/export?format=pdf` — markdown-it-py → HTML → fpdf2 (thuần Python), font DejaVu
(`fonts-dejavu-core` trong image) cho tiếng Việt. Menu Export: "Report (.pdf)".

**Eval: case research + `faithfulness`** — tự động hoá đúng việc review tay ở giai đoạn 1: lấy mẫu đều ≤ 12
câu có trích dẫn, một lệnh gọi judge so từng câu với **bằng chứng** của nguồn được trích (ghi chú đã trích, lưu ở
`steps[-1].evidence`, ≤ 8 × 400 ký tự / nguồn — không đọc lại web). Đo thật: 34 câu có trích dẫn → mẫu 12 →
**12/12 supported**, 2 s, 1 lệnh gọi. Tối đa 10 case research / suite, không có deep.

**Lỗi phát hiện khi chạy thật và đã sửa:**
- Sau khi research con dùng hết quota free tier, **lệnh gọi LLM kế tiếp của agent cha bị 429 → cả run thất bại**
  (credit của run con đã trừ mà không có câu trả lời). Lệnh gọi LLM chính của engine giờ thử lại lỗi tạm thời
  (429 / quá tải / mạng / circuit mở) **trước khi có chữ được stream** (5, 15, 30, 45 s — vượt cửa sổ 60 s của
  quota theo phút). Lần đầu với 4/10/20 s vẫn thất bại; sau khi nới, cùng kịch bản thành công.
- Ô "Mode" của bước workflow dùng chung giá trị `standard` cho "Agent run" và độ sâu Standard → menu đánh dấu
  hai lựa chọn, chọn Standard bị hiểu là Agent run (phát hiện qua ảnh chụp trình duyệt).

**Đã biết, ngoài phạm vi:** model judge của Eval Harness được chọn là model "rẻ nhất" — trên dev đó là Claude
Haiku, tài khoản Anthropic chưa có credit nên `judge` và `faithfulness` báo lỗi trong eval run; hành vi chọn
model có từ trước (đã kiểm chứng faithfulness bằng Gemini).

## 10. Lộ trình

| Giai đoạn | Nội dung |
|---|---|
| **1** ✅ | Pipeline đầy đủ 6 pha; tìm kiếm cắm được (ddgs / Tavily / Brave); fetch + trafilatura + PDF; Knowledge Base của agent; run mode + credit theo depth + gói; live progress; báo cáo + nguồn có link + file .md; test + E2E. |
| 2 ✅ | Xem / sửa kế hoạch trước khi chạy (kiểu Gemini); Deep Research trong Chat; hỏi lại để làm rõ phạm vi. |
| 3 ✅ | `deep_research` thành tool cho agent / workflow; xuất PDF; đánh giá chất lượng báo cáo bằng LLM judge trong Eval Harness. |
