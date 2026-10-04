# Deep Research — phân tích & thiết kế

> Trạng thái: **Giai đoạn 1 ✅ đã triển khai** · Cập nhật: 2026-10-04 · Thuộc [NEXT_GEN_FEATURES](../NEXT_GEN_FEATURES.md) #1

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

## 8. Lộ trình

| Giai đoạn | Nội dung |
|---|---|
| **1** ✅ | Pipeline đầy đủ 6 pha; tìm kiếm cắm được (ddgs / Tavily / Brave); fetch + trafilatura + PDF; Knowledge Base của agent; run mode + credit theo depth + gói; live progress; báo cáo + nguồn có link + file .md; test + E2E. |
| 2 | Xem / sửa kế hoạch trước khi chạy (kiểu Gemini); Deep Research trong Chat; hỏi lại để làm rõ phạm vi. |
| 3 | `deep_research` thành tool cho agent / workflow; xuất PDF; đánh giá chất lượng báo cáo bằng LLM judge trong Eval Harness. |
