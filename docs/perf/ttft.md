# Thời gian tới token đầu tiên (TTFT) khi chat

> 2026-10-07 · branch `perf/ttft` · đo trên tài khoản chính, model `gemini-3.5-flash-lite`, agent test.
> Bộ đo: `core/run_timing.py` → metric `run_ttft_seconds`, `run_startup_phase_seconds{phase}` + log `run_ttft`.

## 1. Đường đi của một tin nhắn

```
UI Enter → POST /chat/sessions/{id}/messages (API: lưu tin, tạo run, preflight credit, .delay)
        → Celery (queue agent_runs) → run_chat_message: tải lịch sử
        → _execute_inner: tải run/agent/user, preflight (giữ credit), usage alerts
        → engine: chọn model, nạp tool, KB ids, … → dựng ngữ cảnh:
             embed câu hỏi (API embedding) → tìm memory → tìm ví dụ → tìm KB (+ rerank bằng LLM)
        → gọi LLM (stream) → token đầu tiên → Redis pub/sub → WebSocket → UI
```

## 2. Hiện trạng (p50, 3 lượt / kịch bản)

| Kịch bản | Người dùng thấy chữ đầu | Server TTFT | Giai đoạn lớn |
|---|---|---|---|
| Agent không có gì để tìm | 1 754 ms | 1 638 ms | embed 596–763, LLM 776–1 027 |
| Agent có memory | 1 627 ms | 1 527 ms | embed 493–513, LLM 764–1 024 |
| Agent có KB | **2 815 ms** | 2 594 ms | **kb_recall 843–1 042** (rerank = 1 lời gọi LLM), embed 493–617, LLM 727–1 135 |

Các giai đoạn khác: queue 30–180 ms (lượt đầu 612), tải 3–38, preflight 16–45, tool 2–45, memory_recall 7–43,
examples 3–14, lịch sử chat 3–24. Embedding ấm vẫn **400–500 ms / lần** (độ trễ API, client đã dùng lại kết nối).

## 3. Phát hiện

| # | Vấn đề | Ảnh hưởng |
|---|---|---|
| P1 | Câu hỏi luôn được embed **sau** khi worker đã tải xong mọi thứ, tuần tự | ~500 ms nằm thẳng trên đường găng |
| P2 | Embed cả khi agent **không có gì để tìm** (agent mới, không memory / ví dụ / KB) | ~500–750 ms vô ích + quota |
| P3 | Câu hỏi lặp lại (FAQ, widget) bị embed lại mỗi lần | ~500 ms |
| P4 | KB prefetch **luôn** rerank bằng LLM, kể cả câu không liên quan tới tài liệu ("Tóm tắt lại…") | ~0.9–1 s mỗi tin nhắn của agent có KB |
| P5 | WebSocket chỉ subscribe pub/sub lúc kết nối, không có phát lại → token phát ra trước khi WS kịp kết nối **bị mất**; run xong đúng lúc giữa "kiểm tra trạng thái" và "subscribe" → **mất `done`, UI treo tới timeout (~2.5 phút)** | Lỗi đúng — càng nhanh càng dễ xảy ra |
| P6 | API gửi task bằng `.delay()` đồng bộ trên event loop | chặn các request khác vài ms |
| P7 | UI mở WebSocket sau khi tải lại danh sách tin nhắn | thêm một vòng request |
| P8 | *(phát hiện khi đo lại)* Agent có KB: dù prefetch đã tìm đúng đoạn, model **vẫn gọi `search_knowledge`** trước khi trả lời (mô tả tool bảo "dùng bất cứ khi nào câu trả lời có thể phụ thuộc tài liệu") → thêm embed + rerank + **một lượt LLM nữa** | **+2.5–4 s** với câu hỏi về tài liệu (người dùng thấy chữ sau 4.5–6 s) |
| P9 | *(phát hiện khi đo lại)* `run_ttft` báo ở **output đầu tiên của model** — kể cả khi đó là lời gọi tool, chưa có chữ nào cho người dùng → metric báo 1.4–2.2 s trong khi người dùng chờ 4.5–6 s | Metric sai lệch với agent dùng tool |
| P10 | Prefetch KB có ít ứng viên (≤ số đoạn trả về) vẫn rerank bằng LLM — rerank không đổi được tập kết quả, chỉ lọc | ~0.85–0.9 s / tin nhắn |
| P11 | Playground: sự kiện publish lên Redis **cache**, còn WebSocket nghe Redis **pub/sub** (sau khi tách Redis ở đợt trước) → Playground không thấy stream | Lỗi đúng |

## 4. Giải pháp

| # | Giải pháp | Dự kiến |
|---|---|---|
| S1 | **Cache embedding câu hỏi trong Redis** (khoá = hash(model + văn bản), TTL 10 phút, có cờ "đang tính") và **API bắt đầu embed ngay khi nhận tin nhắn** (song song với lưu DB, dispatch, queue, tải, preflight); worker dùng kết quả đó. Không prewarm khi agent bật Guardrails *Hide* (không được gửi PII gốc đi) | −200 → −500 ms |
| S2 | **Bỏ embed khi agent không có gì để tìm** (kiểm tra EXISTS memory / ví dụ / KB, ~1 ms) | −500 ms với agent đó |
| S3 | KB prefetch: **bỏ rerank LLM khi không ứng viên nào đủ gần** (khoảng cách vector, trừ tài liệu được nêu tên); câu liên quan vẫn rerank như cũ | −0.9 s với câu không liên quan |
| S4 | **Nhật ký sự kiện + phát lại**: mỗi sự kiện của run có `seq`, lưu vào Redis list (giới hạn, TTL); WS subscribe trước rồi phát lại nhật ký, bỏ trùng theo `seq`; client bỏ sự kiện `seq` đã nhận (kết nối lại không lặp chữ) | Sửa P5 |
| S5 | `.delay()` ra thread trong API | Sửa P6 |
| S6 | UI mở WebSocket ngay khi POST trả về (dùng `run_id` trong response) — **đã có sẵn** trong `ChatArea.onSend` | — |
| S7 | Mô tả `search_knowledge` + chính sách KB (system, tĩnh → không phá prompt cache): *"nếu đoạn trong `<past_context>` đã trả lời được thì trả lời luôn; chỉ tìm thêm phần chưa có"* | Sửa P8 |
| S8 | `run_ttft` báo ở **chữ đầu tiên người dùng thấy**; các bước chỉ gọi tool trước đó gộp thành phase `tool_steps`, mode `stream_after_tools` | Sửa P9 |
| S9 | Prefetch KB với ≤ n ứng viên: bỏ rerank, dùng ngưỡng khoảng cách (như khi rerank tắt) — `rerank = "few"` | Sửa P10 |
| S10 | Playground publish trên Redis pub/sub, kết quả lưu Redis cache | Sửa P11 |

Không làm: bỏ recall memory / KB (đổi chất lượng câu trả lời), đổi model embedding (vector đã lưu không còn khớp).

## 5. Test case

| # | Case | Kỳ vọng | Kết quả |
|---|---|---|---|
| T1 | Unit: cache embedding — lần 2 cùng câu không gọi provider; khác model → khoá khác | | Pass (unit) |
| T2 | Unit: worker chờ kết quả "đang tính" của API; quá hạn thì tự tính; lỗi API không làm hỏng run | | Pass (unit: chờ prewarm, marker kẹt → tự tính, lỗi provider → không để lại marker, Redis chết → vẫn embed) |
| T3 | Unit: Guardrails *Hide* → API **không** prewarm; worker embed văn bản đã che | | Pass (unit: Hide / Block / research → không prewarm) |
| T4 | Unit: agent không memory / ví dụ / KB → không gọi embed; có một trong ba → có | | Pass (unit) · E2E: agent mới không có phase `embed` |
| T5 | Unit: KB — câu không liên quan → không gọi reranker; câu liên quan → có; tài liệu được nêu tên → vẫn giữ | | Pass (unit 4 case: xa → `gated`; ≤ 5 ứng viên → `few` + ngưỡng 0.42; > 5 → rerank; tool → không chặn) |
| T6 | Unit: nhật ký sự kiện có `seq` tăng dần; WS phát lại rồi nối live, không trùng; `done` có trong nhật ký → kết thúc | | Pass (unit: replay + live trùng seq 3 → gửi 1..5 đúng một lần; run đã xong → `done` ngay, không treo) |
| T7 | Unit: client — sự kiện `seq` cũ bị bỏ (kết nối lại) | | **Một phần** — chỉ typecheck + đọc code (`seq <= lastSeq` → bỏ); chưa có unit test frontend cho composable này |
| T8 | E2E (UI, tài khoản chính): 3 kịch bản × 3 lượt — đo TTFT người dùng & server, so với mục 2 | | Pass — xem mục 6 |
| T9 | E2E: **chữ đầu tiên hiện trên UI khớp đầu câu trả lời cuối** (không mất token) ở mọi lượt | | Pass — **0 / 32** lượt mất chữ đầu |
| T10 | E2E: WS kết nối **trễ** (sau khi run đã xong) → nhận đủ câu trả lời + `done`, không treo | | Pass — (a) nối khi đã phát 5 sự kiện: nhận đủ seq 1→32, chữ đầy đủ từ token đầu, không trùng; (b) nối sau khi xong: `done` + đủ câu trả lời trong 0.06–0.45 s |
| T11 | E2E: memory vẫn được recall (agent có memory: bước 1 có `memories_used`); KB vẫn được dùng với câu liên quan (có `retrieval`, có nguồn) | | Pass — memory: bước 1 có 3 `memories_used`; KB: 6/6 câu về tài liệu trả lời đúng giá (4.100 / 3.200 đ/kWh) có `[S1]` và nguồn |
| T13 | Unit: bước 1 chỉ gọi tool → TTFT báo ở chữ đầu của bước sau, `tool_steps` ≈ thời gian bước tool, mode `stream_after_tools` | Như case | Pass (unit) · E2E: server 6 840 vs client 6 937 ms, 4 360 vs 4 471 ms (trước: 1 376 vs 5 964) |
| T14 | E2E (UI): Playground chạy thử → stream chữ dần + `done` | Như case | Pass — 7 `text_delta` + `done`, kết quả hiển thị |
| T12 | Hồi quy: toàn bộ pytest; typecheck + lint frontend | | Pass — pytest **787 passed**, 20 skipped; frontend typecheck 0 lỗi; ruff `app` 114 (không đổi, toàn lỗi cũ) |

## 6. Kết quả đo (p50 người dùng thấy chữ đầu, UI thật, câu hỏi khác nhau mỗi lượt — không trúng cache)

| Kịch bản | Trước | Sau | Ghi chú |
|---|---|---|---|
| Agent mới, không có gì để tìm | 1 754 ms¹ | **1 473 ms** | không embed nữa (S2) |
| Agent thường (có ví dụ / memory cũ) | 1 754 ms | 1 726–1 882 ms | prewarm chỉ chồng được ~0.25 s lên ~0.3–0.7 s embed → lợi rất ít, nằm trong nhiễu của Gemini |
| Agent có memory | 1 627 ms | 1 564–1 601 ms | như trên |
| Agent KB — câu **không** liên quan tài liệu | 2 815 ms | ~1 650 ms | `gated`, không rerank (S3) |
| Agent KB — câu **về** tài liệu | 4 523–5 964 ms² | **1 513–2 219 ms** (5/6 lượt); 3 789–4 526 ms khi model vẫn tìm thêm / Gemini chậm | S7 + S9: `kb_recall` 850–900 → 8–108 ms; bỏ lượt LLM thừa |

¹ Đo cũ trộn "agent mới" vào "agent thường". ² Đo với code đã có S1–S3 + S9 nhưng chưa có S7; code gốc còn chậm hơn (thêm ~0.9 s rerank prefetch).

- Mất chữ đầu: 0 / 32 lượt. Trả lời KB vẫn đúng và có trích dẫn.
- Phần còn lại của TTFT gần như toàn là **Gemini**: `llm_first_token` 750–1 300 ms (có lần 2.7 s), embed 250–700 ms.
- Model (flash-lite) **không phải lúc nào cũng nghe** S7: 1/6 lượt vẫn gọi `search_knowledge` dù prefetch đã có đoạn đúng.
- Sau khi restart worker, run **đầu tiên** chờ queue 1.5–2.5 s (worker nguội) — chỉ xảy ra sau deploy.
- Quan sát ngoài phạm vi: câu hỏi nối tiếp ("Cho một ví dụ") đôi khi trích `[S1]` của lượt trước trong khi run này không có nguồn.
