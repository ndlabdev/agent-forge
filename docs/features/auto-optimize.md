# Auto-Optimize — phân tích & thiết kế

> Trạng thái: **Giai đoạn 0–3 ✅ đã triển khai** (E2E với LLM thật chờ quota Gemini reset) · Cập nhật: 2026-10-04 · Thuộc [NEXT_GEN_FEATURES](../NEXT_GEN_FEATURES.md) #3

## 1. Mục tiêu

Nút **"Tối ưu agent"**: hệ thống gom các lần agent làm chưa tốt (run bị 👎, eval case thất bại), chẩn đoán
nguyên nhân gốc, đề xuất **chỉnh sửa system prompt**, rồi **tự kiểm chứng** đề xuất bằng cách chạy lại
chính các trường hợp đó với prompt mới — và chứng minh nó **không làm hỏng** những gì đang tốt (run 👍,
eval case đang đạt). Người dùng xem chẩn đoán, diff, bảng điểm trước / sau rồi mới áp dụng (tạo version
mới, hoàn tác được).

**Không làm:** tự áp dụng khi chưa có người duyệt; tự đổi model / tool (chỉ gợi ý); fine-tuning.

## 2. Các hệ thống / nghiên cứu tham chiếu

| Nguồn | Điểm đáng học |
|---|---|
| **ProTeGi / "textual gradients"** (Pryzant 2023), **TextGrad** (2024) | Phê bình lỗi bằng ngôn ngữ ("gradient") → sửa prompt theo hướng phê bình. Hiệu quả hơn viết lại mù. |
| **OPRO** (DeepMind 2023), **APE** | LLM sinh nhiều prompt ứng viên, chấm trên tập đánh giá, giữ cái tốt nhất. |
| **DSPy MIPRO / GEPA** | Tối ưu theo một metric có thể đo; chống overfit bằng tập kiểm chứng; phản tư trên trace lỗi. |
| **OpenAI / Anthropic prompt improver** (console) | Cải thiện prompt + so sánh trước / sau trên test case; con người duyệt. |
| **LangSmith / Braintrust** | Biến feedback production thành dataset → eval hồi quy (regression) trước khi deploy. |

**Kết luận thiết kế:** quy trình *chẩn đoán → sửa có mục tiêu → kiểm chứng trên cả lỗi lẫn mẫu tốt → con người
duyệt*. Một vòng (không lặp tự động) để chi phí có trần rõ ràng; muốn tốt hơn nữa thì chạy lại.

## 3. Hiện trạng đo được (dev, 2026-10-04)

| Nguyên liệu | Có gì | Hạn chế quyết định thiết kế |
|---|---|---|
| Eval Harness | suite / case / assertion (contains, regex, judge, source, faithfulness), so sánh baseline (fixed / regressed) | **0 eval suite trong DB.** Người dùng hiếm khi tự viết test → Auto-Optimize **không thể chỉ dựa vào eval**. Eval luôn chạy **cấu hình hiện tại** của agent (không có prompt override). Chạy tuần tự. |
| 👍/👎 | `runs.rating` ∈ {-1, 0, 1} trên trang run | **8 👎 / 24 👍**, nhưng **không có lý do** ("sai ở đâu?"). **Chat không có nút đánh giá** — trong khi chat là nơi dùng nhiều nhất. |
| Learned Examples | run 👍 → few-shot (recall theo embedding) | Nếu một run 👍 vừa là example vừa là case kiểm tra → câu trả lời bị "lộ" vào context. |
| Agent versions | PUT agent → snapshot; restore; diff (VersionHistory) | Dùng được nguyên để áp dụng / hoàn tác. |
| A/B test | variant override `system_prompt` trên agent đã `expunge` (REL-6) | Mẫu sẵn để chạy prompt ứng viên **không ghi vào agent thật**. |
| Judge của eval | `select_model(..., "evaluate output")` → model **rẻ nhất** | Trên dev ra Claude Haiku (không có credit) → **mọi judge lỗi**. Auto-Optimize phụ thuộc judge → phải sửa trước. |
| Tool có tác dụng phụ | email_send, slack_notify, http_request, github, google_sheets, MCP, custom tool… | Eval chạy tool **thật**. Tối ưu chạy mỗi case 2–3 lần → có thể **gửi email / gọi webhook thật nhiều lần**. |
| Prompt template | agent có thể lấy prompt từ Prompt Library (`prompt_template_id`) | Sửa `agent.system_prompt` không có tác dụng khi agent đang link template. |
| Quota | Gemini free 500 request/ngày; hết quota ngày → pipeline vẫn retry tới hết deadline | Một lần tối ưu ~150–250 request → phải **dừng ngay khi hết quota ngày** thay vì treo. |

## 4. Quyết định thiết kế (và lý do)

**Q1. Dữ liệu đầu vào: "tập tối ưu" tự lắp, không bắt người dùng viết test.**
Lý do: 0 suite trong DB. Tập tối ưu gồm hai loại case:

| Loại | Nguồn | Cách chấm (prompt ứng viên) |
|---|---|---|
| **Lỗi** (cần sửa) | eval case thất bại (lần chạy gần nhất); run 👎 (kèm lý do nếu có) | eval: chạy lại assertion của case. 👎: judge so sánh cặp *"câu trả lời mới có khắc phục được vấn đề [lý do] so với câu cũ không?"* |
| **Bảo vệ** (không được hỏng) | eval case đang đạt; run 👍 | eval: assertion. 👍: judge so sánh cặp *"câu mới có tốt ít nhất bằng câu đã được duyệt không?"* |

~~Run 👍/👎 đã có sẵn output cũ → không cần chạy baseline.~~ **Đổi khi triển khai:** baseline luôn được **chạy lại
với prompt hiện tại**. Lý do: run không lưu version agent (câu trả lời cũ có thể từ một prompt đời trước — so sánh
với nó sẽ ghi công nhầm cho ứng viên), và dữ liệu web đã đổi theo thời gian. Câu trả lời cũ vẫn được dùng làm
**tham chiếu cho judge** (câu bị 👎 / câu đã được duyệt). Bù lại chi phí: giảm trần xuống 8 lỗi + 8 bảo vệ.

**Q2. Chỉ tối ưu system prompt; tool / model chỉ gợi ý.** Prompt là thứ đo được, hoàn tác được, chi phí
không đổi. Đổi model đổi chi phí; thêm tool đổi quyền hạn → người dùng tự quyết (hiện thành "gợi ý").

**Q3. Ứng viên là *các chỉnh sửa có mục tiêu*, không viết lại toàn bộ.** Optimizer trả về danh sách edit
`{op: add|replace|remove, old?, new, why, fixes: [case ids]}` áp lên prompt gốc. Lý do: giữ giọng văn và ý đồ
của người dùng, diff nhỏ dễ duyệt, mỗi dòng sửa truy được về lỗi nó nhắm tới. Edit có `old` không khớp → bỏ.
2 ứng viên khác chiến lược: **A — tối thiểu** (sửa ít nhất có thể), **B — đầy đủ** (sắp xếp lại / bổ sung
quy tắc). Không quá 2: chi phí tăng tuyến tính theo số ứng viên, lợi ích giảm dần.

**Q4. Chống nhiễu (LLM không tất định).** Một case có thể đổi đạt / không đạt ngẫu nhiên. Quy tắc:
- Case nào **đổi kết quả** (fixed hoặc regressed) được **chạy lại thêm 1 lần với cả prompt hiện tại lẫn ứng
  viên**; chỉ tính khi cả hai nhất quán 2/2 (nhiễu có thể nằm ở phía baseline). Tối đa 6 case / ứng viên, ưu tiên
  hồi quy; hồi quy không kiểm tra lại được vẫn **tính là hồi quy** (thận trọng).
- Báo cáo trung thực: "sửa được 3/5 lỗi (đã xác nhận), 0 hồi quy", kèm từng case.

**Q5. Chống overfit / học vẹt / prompt injection.**
- Optimizer chỉ được viết **quy tắc tổng quát**; prompt nói rõ không chép nội dung case.
- **Kiểm tra tự động:** ứng viên chứa chuỗi ≥ 8 từ liên tiếp trùng với input / output / expected của case →
  loại edit đó. Chặn cả học vẹt lẫn text injection từ task của người dùng widget lọt vào system prompt.
- Case 👎/👍 luôn đánh dấu là *dữ liệu không tin cậy* trong prompt của optimizer.
- Con người duyệt diff trước khi áp dụng (cổng cuối).

**Q6. Không tác dụng phụ khi tối ưu.** Trong các run tối ưu, chỉ tool **đọc** được chạy thật (allowlist:
web_search, web_scrape, knowledge base, calculator, json_transform, regex_tool, pdf_read, code_execute
sandbox). Mọi tool khác (email, slack, http, github, sheets, MCP, custom, image, TTS, deep_research…) trả kết
quả giả *"[dry run] tool không được thực thi; giả định thành công"* — agent vẫn đi đúng luồng quyết định,
input của lệnh gọi vẫn được ghi để judge thấy agent *định* làm gì. Allowlist (không phải denylist) → tool mới /
MCP mặc định an toàn. Tool cần approval cũng dry-run → không chặn worker chờ người duyệt.

**Q7. Công bằng khi so sánh.** Memory và Learned Examples được recall như bình thường cho mọi cấu hình
(giống nhau → công bằng), **trừ** example sinh ra từ chính run đang được dùng làm case (tránh lộ đáp án).
Run tối ưu không ghi memory, không tạo example, không tính vào thống kê agent.

**Q8. Judge đáng tin.** Thứ tự chọn: `EVAL_JUDGE_MODEL` (cấu hình) → model rẻ nhất **thực sự gọi được**
(provider có key / BYOK, circuit không mở). Cùng một judge cho mọi ứng viên trong một lần tối ưu. Sửa này
áp dụng cho cả Eval Harness hiện có.

**Q9. Model của optimizer.** `OPTIMIZER_MODEL` (khuyến nghị model mạnh) → nếu trống dùng model của agent
(key BYOK của người dùng nếu có). Chỉ 2 lệnh gọi (chẩn đoán, đề xuất).

**Q10. Phạm vi & giới hạn.**
- Cần ≥ 2 case lỗi (👎 hoặc eval thất bại). Lấy tối đa 8 lỗi + 8 bảo vệ: eval case trước (assertion chính xác),
  rồi run được đánh giá mới nhất; bỏ trùng task; bỏ run research, run con, run có file người dùng tải lên.
- Gói Pro / Business (như Eval Harness).
- Bỏ qua eval case research (đắt ×5–×12, nhiễu cao) ở bản đầu.
- Agent link Prompt Library template → chưa hỗ trợ (giải thích rõ; gợi ý bỏ link hoặc sửa template).
- 1 lần tối ưu đang chạy / agent; tối đa 5 lần / ngày / người dùng.
- Ứng viên không dài quá `max(1.6 × gốc, gốc + 2.000 ký tự)` (prompt dài = mỗi run tốn hơn).

## 5. Luồng

```
[Tối ưu agent]  ── GET /agents/{id}/optimize/preview
                    đủ dữ liệu? (≥3 lỗi) · số case lỗi / bảo vệ · judge · cảnh báo tool dry-run
                    ước tính credit tối đa · lý do nếu chưa chạy được
        │ POST /agents/{id}/optimizations
        ▼
Celery optimize_agent
  1. Collect     lắp tập tối ưu (eval thất bại / đạt + run 👎 / 👍), baseline eval nếu cần
  2. Diagnose    (optimizer) nhóm lỗi thành 1–4 nguyên nhân gốc, mỗi nguyên nhân → case liên quan
  3. Propose     (optimizer) ứng viên A (tối thiểu), B (đầy đủ) dạng edit → áp dụng → guard
                 (khớp `old`, độ dài, chống trùng chuỗi)
  4. Evaluate    chạy mọi case với từng ứng viên (dry-run tool) → chấm (assertion / judge cặp)
  5. Confirm     chạy lại các case đổi kết quả → chỉ giữ thay đổi nhất quán
  6. Recommend   điểm = fixed − 2 × regressed; đề xuất khi fixed ≥ 1 và regressed = 0; hoà → prompt ngắn hơn
        │  thông báo "Đề xuất tối ưu sẵn sàng"
        ▼
Màn hình kết quả: nguyên nhân gốc → ứng viên (điểm, fixed / regressed, Δ độ dài) → diff → từng case trước / sau
        [Áp dụng] → PUT agent (snapshot version cũ) · [Sửa rồi áp dụng] · [Bỏ]
```

## 6. Dữ liệu

- `agent_optimizations`: id, agent_id, user_id, status (queued / running / ready / applied / discarded /
  failed), phase, base_version, base_prompt, cases (JSONB — tập tối ưu đã lắp, có nguồn), diagnosis (JSONB),
  candidates (JSONB: edits, prompt, kết quả từng case, fixed, regressed, score), recommended, judge_model,
  optimizer_model, credits_used, total_cost, error, applied_version, timestamps.
- `runs.feedback` (JSONB, giai đoạn 3): `{reason: wrong | incomplete | ignored_instructions | format |
  too_long | other, comment}`; `runs.purpose = "optimize"` cho run do tối ưu tạo (ẩn khỏi lịch sử run thường,
  không tính thống kê).
- `eval_runs.agent_version` — biết baseline còn dùng lại được không.

## 7. Chi phí (ví dụ 8 lỗi + 8 bảo vệ, model 1 credit)

| Hạng mục | Run |
|---|---|
| Baseline | 0 cho case từ 👍/👎; eval case: 0 nếu dùng lại được |
| Baseline (prompt hiện tại) × 16 case | 16 |
| 2 ứng viên × 16 case | 32 |
| Xác nhận case đổi kết quả | ~4–12 |
| Optimizer | 2 lệnh gọi |
| **Tổng** | **~50–60 credit** (tối đa ~72 được giữ chỗ, dư hoàn lại); judge không tính credit (như eval); lượt chạy lỗi không tính |

Ước tính tối đa hiện trước khi bấm chạy; tính theo thực tế. Thời gian ~5–10 phút (tuần tự).
Free tier Gemini: ~150–250 request → khoảng ⅓–½ quota ngày.

## 8. Kế hoạch triển khai

| Giai đoạn | Nội dung | Tiêu chí xong |
|---|---|---|
| **0 — nền móng** (cũng sửa lỗi cho tính năng hiện có) | (a) judge chọn model gọi được + `EVAL_JUDGE_MODEL`; (b) hết quota ngày (429 "retry in giờ") → dừng ngay, báo rõ, ở engine + research; (c) chạy agent với prompt override không ghi DB; (d) dry-run tool ngoài allowlist; (e) `eval_runs.agent_version` | test đơn vị cho từng mục; eval judge chạy được trên dev; run hết quota lỗi trong vài giây kèm thông báo rõ |
| **1 — lõi tối ưu** | bảng `agent_optimizations`, collect / diagnose / propose / guard / evaluate / confirm / recommend, API preview / start / get / apply / discard, credit, giới hạn, thông báo | test mỗi pha (LLM giả lập), test quy tắc chống nhiễu / overfit / độ dài, test apply tạo version; E2E thật trên agent có lỗi cố ý (ví dụ prompt thiếu quy tắc định dạng) → đề xuất sửa được, 0 hồi quy |
| **2 — giao diện** | tab "Tối ưu" ở agent: preview + ước tính, tiến độ live, nguyên nhân gốc, thẻ ứng viên, diff, bảng case trước / sau, áp dụng / sửa / bỏ, lịch sử tối ưu | kiểm tra trên trình duyệt thật, không lỗi console, typecheck / lint |
| **3 — vòng phản hồi** | 👎 hỏi lý do (tuỳ chọn); 👍/👎 trong **chat**; ~~"Thêm vào eval suite" từ run 👎~~ → chuyển sang giai đoạn 4 (Auto-Optimize đã dùng thẳng run 👎) | đánh giá trong chat → xuất hiện trong preview tối ưu |
| **4 — sau này** | "Thêm vào eval suite" từ run 👎; gợi ý tool / model thành hành động; tập holdout khi ≥ 12 case; tối ưu định kỳ + cảnh báo hồi quy; tối ưu cả Prompt Library template; case eval research | — |

**Rủi ro chính:** chất lượng đề xuất phụ thuộc model optimizer (model yếu → đề xuất yếu; báo trung thực "không
tìm được cải thiện" là kết quả hợp lệ); judge so sánh cặp có thiên vị vị trí / độ dài (rubric rõ, ngẫu nhiên
thứ tự A/B); dữ liệu 👎 không lý do cho tín hiệu yếu (giai đoạn 3 khắc phục); quota free tier.

## 9. Đã triển khai & kiểm chứng (2026-10-04)

**Code:** `app/core/optimize/` (collect · runner · edits · prompts · service), `app/api/v1/optimizations.py`,
`app/tools/dry_run.py`, migration `a0p1t2i3m4z5` (bảng `agent_optimizations`, cột `runs.feedback`), task Celery
`optimize_agent`. Giao diện: tab **Optimize** của agent (`OptimizeTab.vue`, `optimize/CandidateCard.vue`), nút 👎 hỏi
lý do (`RatingButton.vue`), 👍/👎 trong chat.

**Giai đoạn 0 (cũng sửa cho tính năng có sẵn):**
- Hết quota (Google "retry in ≥ 10 phút" / daily, OpenAI hết credit, Anthropic hết credit) → không retry, báo
  "AI provider quota is used up … resets in about Xh Ym". Đo thật: research / tối ưu dừng sau **3 giây** thay vì treo
  20 phút.
- Judge: `EVAL_JUDGE_MODEL` → model rẻ nhất **cùng provider với agent** (trên dev giờ là Gemini, không còn Claude Haiku
  hết credit). Áp dụng cho cả Eval Harness.
- Engine `dry_run_tools`: tool ngoài allowlist trả stub, không chờ approval; example của chính task đang replay không
  được recall.

**Test:** 28 test mới (`tests/test_auto_optimize.py`) — nhận diện quota, judge, dry-run (cả trên engine thật), edit +
chống chép case, quy tắc quyết định (nhiễu không tính là hồi quy, hồi quy không kiểm tra được vẫn tính), gom case,
**trọn một lần tối ưu** (đếm chính xác số lượt replay và credit), quota huỷ các replay song song, apply tạo version +
từ chối kết quả cũ, API, lý do 👎 + rating trong chat. Toàn bộ suite: 469 pass.

**Live:** preview, chặn chạy trùng (409), hết quota → thất bại sau 3 giây, **0 credit** bị trừ, giao dịch hoàn đúng.
Lỗi tìm ra khi chạy thật và đã sửa: replay lỗi vẫn bị tính 1 credit; các replay song song vẫn chạy tiếp sau khi lần
tối ưu đã thất bại (đổi sang `TaskGroup`). Giao diện kiểm tra trên trình duyệt (kết quả do runner thật tạo, LLM giả
lập): đề xuất / không đề xuất, diff, bảng case, hộp xác nhận khi áp dụng bản có hồi quy, áp dụng → version 2, 👎 kèm lý
do trong chat lưu vào DB và còn sau khi tải lại trang; không lỗi console.

**Còn lại:** chạy E2E với LLM thật khi quota Gemini reset (hoặc khi có model trả phí) — đo chất lượng đề xuất thật và
thời gian của một lần tối ưu.
