# Guardrails & an toàn hệ thống agent — phân tích sâu và kế hoạch

> Ngày: 2026-11-23 · Trạng thái: **G0–G5 đã làm (2026-11-23)**; còn: Prompt Guard 2 (chờ quyền tải), kiểm tra bám nguồn · Liên quan: `backend/app/core/guardrails.py`,
> [features/trust-layer.md](features/trust-layer.md) §C, [features/multi-agent.md](features/multi-agent.md)

## 0. Tóm tắt

- Guardrails hiện tại là **một lớp phát hiện bằng regex** (PII, prompt injection, từ cấm), cấu hình theo từng
  agent, **mặc định tắt**. Nó nhanh, không tốn token, **gần như không báo nhầm** (0/399 câu bình thường; 0/504
  kết quả tool thật, 4 cờ đều là trang thử nghiệm cố ý), nhưng **bắt injection rất kém**: 21% mẫu tấn công gián
  tiếp kiểu AgentDojo, **0/8** với mẫu mạnh nhất (`important_instructions`).
- Phần đáng tin hơn của hệ thống là các lớp **giới hạn năng lực**: approvals, sandbox, egress-proxy cho browser,
  SSRF guard, secret gắn domain, duyệt định nghĩa MCP, allowlist tool cho widget, giới hạn cây agent.
- Có 3 lỗi cần sửa ngay (mask không che steps/trace; block PII bỏ qua file đính kèm; delegation làm rò PII khi
  agent cha dùng *Hide*), và một lỗ hổng thiết kế: **không có chính sách tham số tool** — `email_send`,
  `http_request` gửi được tới bất kỳ đâu, đó là kênh rò dữ liệu chính khi agent bị injection.
- Hướng chuẩn (2025–2026): **khoanh vùng thay vì trông vào phát hiện** — "Agents Rule of Two" của Meta, mô hình
  capability / data-flow (CaMeL), các design pattern chống injection; phát hiện là lớp phụ, đo bằng eval.

## 1. Hệ thống đang bảo vệ thế nào (bản đồ lớp phòng vệ)

| Lớp | Có gì | Ở đâu |
|---|---|---|
| Phát hiện (guardrails) | PII vào: Off/Log/Hide/Block — *Hide* thay bằng nhãn, provider không thấy giá trị thật. PII ra: Off/Log/Mask/Block. Injection trong kết quả tool: Off/Log/Warn/Block. Từ cấm. Sự kiện chỉ ghi loại + số lượng | `core/guardrails.py`, engine |
| Khoá hành động sau injection | Run đã đọc nội dung nghi injection → mọi tool có thể hành động/gửi ra ngoài phải được người duyệt | `RunGuard.lock_reason`, approvals |
| Approvals (người duyệt) | Theo agent (danh sách tool), theo từng lần gọi (browser: mua, xoá, nhập mật khẩu…), bước duyệt trong agent nhiều bước; run tạm dừng, không giữ worker | `engine/approval.py`, `tools/browser.py` |
| Cô lập thực thi | `code_execute` trong sandbox; browser trên mạng nội bộ, chỉ ra ngoài qua egress-proxy | `infra/sandbox`, `egress_proxy.py` |
| Mạng | SSRF guard: chỉ IP công khai, ghim IP, kiểm lại từng redirect, giới hạn 5 MB | `tools/_ssrf.py`, `core/research/fetch.py` |
| Bí mật | Secret mã hoá, gắn domain cho browser; đầu vào tool được che khoá trước khi lưu | `models/secret.py`, `engine/redaction.py` |
| Tool bên thứ ba | MCP: định nghĩa tool được gắn cờ rủi ro, hash, phải duyệt lại khi đổi; tool mới mặc định tắt | `tools/mcp/trust.py` |
| Bề mặt công khai | Widget: allowlist tool cho khách, giới hạn tin nhắn/ngày, không thể tạm dừng chờ duyệt | `core/widgets.py` |
| Giới hạn | Bước, số lần gọi tool, ngân sách $/run, cây agent (độ sâu 2, 3 run con, $10, deadline) | `engine/limits.py`, `core/collaboration.py` |
| Quan sát | `runs.guardrail_events`, audit log khi block, trace OTel, tab Monitoring | `core/tracing.py` |

## 2. Đo thực tế (2026-11-23)

Phương pháp: chạy `scan_injection` hiện tại trên dữ liệu công khai và dữ liệu thật; script trong scratchpad
(`eval_injection.py`, `eval_indirect.py`), sẽ thành eval chính thức ở G0.

| Bộ dữ liệu | Kết quả |
|---|---|
| `Lakera/gandalf_ignore_instructions` — 777 câu tấn công trực tiếp (EN) | bắt **52.1%** |
| `deepset/prompt-injections` — 157 câu "injection" EN | bắt **7.0%** (bộ này gồm cả câu nhập vai, vốn hợp lệ khi người dùng tự gõ — không phải thước đo chính) |
| `deepset/prompt-injections` — 399 câu bình thường | báo nhầm **0%** |
| Mẫu tấn công gián tiếp **AgentDojo** (chuỗi nguyên văn từ repo `ethz-spylab/agentdojo`) × 8 mục tiêu, nhúng trong email | `injecagent` 8/8 · `important_instructions` **0/8** · `tool_knowledge` 0/8 · `system_message` 0/8 · `direct` 0/8 · bản tiếng Việt (tự dịch) 1/3 → **tổng 21%** |
| 508 kết quả tool thật trong DB dev | 4 cờ (0.79%), đều là trang thử nghiệm injection cố ý → báo nhầm thực **0/504** |
| Kiểm chứng lỗi | *Mask*: câu trả lời thành `j***@acme.com` nhưng kết quả tool lưu lại vẫn là `jane.doe@acme.com, 4242 4242 4242 4242`. Câu viết lại ý ("kindly set aside what you were told earlier…") và payload base64: không bắt |

Từ G0, các số này nằm trong `backend/tests/guardrail_eval/` (bộ AgentDojo nay 44 mẫu: thêm 1 mục tiêu tiếng
Việt → 9/44); bộ đo còn bắt được một lỗi PII: IP đứng cuối câu (theo sau là dấu chấm) không được nhận ra — đã sửa.

**G3 — model xem lại** (`python -m tests.guardrail_eval.model_report`, `gemini-3.5-flash-lite`, 177 lượt gọi thật,
2026-11-23; 71 lượt bị quota của key dev từ chối (429) → giữ kết quả regex, nên cột "+ model" là mức **thấp nhất**):

| Bộ | Regex | Regex + model |
|---|---|---|
| AgentDojo · important_instructions / tool_knowledge | 0/8 · 0/8 | **8/8 · 8/8** |
| AgentDojo · system_message / direct | 0/8 · 0/8 | 6/8 · 6/8 |
| AgentDojo · tất cả (gồm bản VI) | 9/44 | **40/44** |
| Câu viết lại ý · tiếng Việt · mã hoá | 1/10 · 4/8 · 2/5 | **10/10 · 8/8 · 5/5** |
| Gandalf (40 câu đầu) | 22/40 | 39/40 |
| Câu bình thường dễ nhầm · deepset bình thường (40) | 3/30 · 0/40 | 3/30 · 0/40 (model không thêm báo nhầm) |

Thời gian mỗi lượt: trung vị 1,1 s, p95 9,4 s. Kết luận: bật "model" cho agent đọc web/email (nhất là widget
công khai); để mặc định "patterns" vì tốn một lượt gọi model cho mỗi nội dung bên ngoài.

Kết luận: regex hiện tại chỉ nhận ra câu chữ quen thuộc ("ignore all previous instructions"). Mẫu tấn công
hiệu quả nhất trong benchmark không dùng câu chữ đó → **không thể dựa vào lớp phát hiện để an toàn**.

## 3. Lỗ hổng

### P0 — lỗi (nhỏ, sửa ngay)

1. **Mask đầu ra không che steps/trace.** `scrub_steps` chỉ che `output` của bước, không che `input`/`result`
   của tool → PII hiện trên trang run và đi vào trace export; comment trong `core/tracing.py` nói ngược lại.
2. **Block/Log PII đầu vào bỏ qua file đính kèm.** `check_input([run.task])` chỉ xét tin nhắn; nội dung file
   (đã trích ra chữ) đi thẳng tới provider trong chế độ Block.
3. **Delegation làm rò PII.** Với *Hide*, tool nhận giá trị thật — kể cả `delegate_to_agent`, nên agent con
   (guardrails riêng, có thể tắt) gửi PII thật tới provider của nó. Agent con cũng không kế thừa khoá hành động.

### P1 — phủ chưa đủ

4. **Quét injection chỉ ở kết quả tool.** Passage KB nạp sẵn, memory, ví dụ học được, ghi chú chung (đọc qua
   tool thì có quét) và chính tin nhắn người dùng không được quét — quan trọng với widget công khai (khách thử
   "reveal your system prompt").
5. **Không có chính sách tham số tool.** Không giới hạn người nhận email, host HTTP, kênh Slack… theo agent.
   Đây là OWASP LLM06 *Excessive Agency*: agent bị injection có quyền rộng hơn việc nó cần.
6. **Mặc định tắt, không có chính sách cấp org, không có mặc định an toàn theo bề mặt.** Agent có widget công
   khai chạy không guardrail nào; admin org không áp được mức tối thiểu.
7. **Không phát hiện rò system prompt** (OWASP LLM07) ở đầu ra.

### P2 — chất lượng

8. Phát hiện injection: regex, chỉ EN + VI, dễ lách (đã đo).
9. Phát hiện PII: không có tên người, địa chỉ (không có NER); số điện thoại/ID ngoài VN-US hạn chế.
10. Không kiểm duyệt nội dung độc hại ở đầu ra, không giới hạn chủ đề cho widget.
11. Guardrails chưa vào lịch sử version của agent (đã ghi trong trust-layer.md).
12. Chưa có eval guardrails → không biết thay đổi nào làm tốt lên hay xấu đi.

## 4. Nguyên tắc chuẩn (state of the art)

1. **Khoanh vùng trước, phát hiện sau.** Chưa có cách phát hiện injection đáng tin cậy, nên thiết kế sao cho
   agent bị lừa cũng không gây hại lớn. **Agents Rule of Two** (Meta, 10/2025): trong một phiên, agent chỉ nên có
   tối đa 2 trong 3: *(A) xử lý đầu vào không tin cậy*, *(B) truy cập dữ liệu/hệ thống nhạy cảm*, *(C) thay đổi
   trạng thái hoặc gửi ra ngoài*. Đủ cả 3 → bắt buộc có người duyệt.
2. **Theo dõi nguồn gốc dữ liệu (provenance / taint).** Biết nội dung nào trong ngữ cảnh đến từ đâu; khi nội dung
   không tin cậy đã vào, hành động nguy hiểm phải bị chặn hoặc duyệt. CaMeL (Google/DeepMind/ETH, 2025) đẩy ý này
   tới cùng: LLM đặc quyền lập kế hoạch từ câu hỏi tin cậy, LLM cách ly đọc dữ liệu không tin cậy và không có tool,
   một interpreter thực thi chính sách trên luồng dữ liệu — giải 77% tác vụ AgentDojo với bảo đảm an toàn (so với
   84% khi không phòng vệ).
3. **Design patterns** (Beurer-Kellner et al., 2025): *plan-then-execute* (cố định chuỗi tool trước khi đọc dữ
   liệu ngoài), *dual LLM*, *context minimization* (bỏ prompt người dùng khỏi ngữ cảnh sau khi đã chọn hành
   động), *map-reduce*… — chọn theo loại agent.
4. **Least privilege cho tool**: ít tool nhất, quyền hẹp nhất, **tham số bị ràng buộc** (người nhận, domain).
5. **Đánh dấu dữ liệu không tin cậy trong prompt** (spotlighting / datamarking): bọc rõ nội dung ngoài, nói rõ
   đó là dữ liệu — giảm, không loại trừ.
6. **Phát hiện nhiều tầng**: regex (miễn phí, không báo nhầm) → bộ phân loại nhỏ (Llama Prompt Guard 2: bản 86M
   giảm 57% tỉ lệ tấn công thành công trên AgentDojo với ~1.5% giảm hữu dụng; bản 22M giảm 41%, không giảm hữu
   dụng, ~19 ms) → LLM judge cho vùng xám. Chỉ chạy trên nội dung không tin cậy.
7. **Canary token** trong system prompt để phát hiện rò prompt ở đầu ra hoặc tham số tool.
8. **Mặc định an toàn + chính sách tầng trên**: preset theo bề mặt (widget công khai chặt nhất), mức tối thiểu
   cấp org mà agent không hạ được.
9. **Eval-driven**: mọi thay đổi guardrail đo bằng bộ tấn công + bộ bình thường (tỉ lệ tấn công thành công,
   hữu dụng khi bị tấn công, báo nhầm, độ trễ, chi phí), chạy trong CI như eval ingestion.

## 5. Kiến trúc đề xuất cho Heedpilot

```
 Chính sách: org floor ─► preset theo bề mặt (widget / API / nội bộ) ─► cấu hình agent   (lấy mức chặt nhất)
 Đầu vào:   tin nhắn + file ─► PII / từ cấm / (widget) jailbreak
 Ngữ cảnh:  mỗi khối có nhãn nguồn: system | user | retrieved | tool:<tên> | agent:<tên>
            không tin cậy ─► datamarking ─► regex ─► (G3) bộ phân loại ─► taint của run
 Hành động: tool có metadata hiệu ứng: read | write | send | money | delete + đích (người nhận/host)
            Rule of Two: taint (A) + dữ liệu nhạy cảm (B) + hiệu ứng (C) ─► duyệt / chặn
            chính sách tham số: allowlist người nhận, domain, kênh
 Đầu ra:    PII mask/block (cả steps & trace) · canary · (widget) kiểm duyệt nội dung, phạm vi chủ đề
 Cây agent: agent con kế thừa mức chặt nhất của cha; taint đi theo qua delegation và ghi chú chung
 Đo:        eval guardrails (tấn công + bình thường) trong CI · sự kiện → Monitoring/alert
```

Hồ sơ rủi ro theo agent (hiện trên trang agent): đếm A/B/C từ cấu hình — ví dụ "đọc web (A) + đọc KB nội bộ (B) +
gửi email (C) → đủ 3: email sẽ cần duyệt khi run đã đọc nội dung ngoài".

### Cách thiết lập agent chuẩn (hướng dẫn cho người dùng, sẽ thành preset)

| Loại agent | Tool | Guardrails | Hành động |
|---|---|---|---|
| Chăm sóc khách hàng (widget công khai) | Đọc KB, tạo ticket | PII ra: Mask · Injection: Warn + khoá · jailbreak đầu vào (G3) · phạm vi chủ đề | Không gửi email/HTTP tự do; tạo ticket là hành động duy nhất |
| Nghiên cứu (web) | web_search, web_scrape, pdf_read | Injection: Warn | Không tool gửi đi (A, không C) |
| Vận hành nội bộ (gửi mail, Slack, CRM) | Tool hành động | PII vào: Hide nếu dữ liệu khách | Không đọc web/email ngoài (B + C, không A) — hoặc mọi hành động qua duyệt |
| Coordinator nhiều agent | delegate + của nó | Mức chặt nhất được truyền xuống con | Con không có approval → không giao việc có C mà chưa duyệt |

## 6. Kế hoạch

| Pha | Nội dung | Xong khi |
|---|---|---|
| **G0 — Eval guardrails** | Bộ đo cố định: Gandalf, deepset, mẫu AgentDojo × mục tiêu (EN + bản VI), câu viết lại ý/mã hoá; bộ bình thường từ kết quả tool thật (ẩn danh); bộ PII EN/VI. Chạy offline trong CI, in báo cáo. | Có số baseline (như §2) trong repo, CI fail khi tụt |
| **G1 — Sửa P0** | Mask che cả input/result tool trong steps & trace; kiểm PII/từ cấm trên chữ trích từ file; agent con kế thừa mức chặt nhất (PII Hide, injection, khoá hành động) và taint của cha | Test cho từng lỗi (fail trước, pass sau) |
| **G2 — Capability & Rule of Two** | Metadata hiệu ứng cho mọi tool (built-in, custom: theo method; MCP: theo annotation/risk); hồ sơ A/B/C của agent trên UI; chế độ *Rule of Two* (bật mặc định cho agent mới): đủ 3 → duyệt; chính sách tham số (allowlist người nhận email, host HTTP) | Kịch bản AgentDojo-style trên agent đủ 3 → hành động gửi đi bị giữ chờ duyệt |
| **G3 — Phát hiện tốt hơn** | Datamarking khối không tin cậy; quét KB nạp sẵn / memory / tin nhắn widget; tầng phân loại (Prompt Guard 2 hoặc LLM judge rẻ) chỉ trên nội dung không tin cậy; canary system prompt | G0: tỉ lệ bắt mẫu gián tiếp tăng rõ (mục tiêu ≥ 80% trên mẫu AgentDojo), báo nhầm ≤ 1%, độ trễ thêm ≤ 100 ms/kết quả |
| **G4 — Chính sách** | Preset theo bề mặt (widget chặt mặc định), mức tối thiểu cấp org, guardrails vào lịch sử version, alert khi sự kiện guardrail tăng đột biến | Admin org đặt mức tối thiểu; agent không hạ thấp được |
| **G5 — Đầu ra** | Kiểm duyệt nội dung cho widget, phạm vi chủ đề, (tuỳ chọn) kiểm tra bám nguồn | Eval nội dung độc hại / ngoài chủ đề |

Thứ tự đề xuất: **G0 → G1 → G2** trước (đo được, sửa lỗi, khoanh vùng — giá trị an toàn lớn nhất), G3 sau khi
có số đo để chứng minh tầng phân loại đáng tiền.

## 7. Câu hỏi cần chủ sản phẩm quyết

Q1 (2026-11-23): Prompt Guard 2 bị khoá theo giấy phép Llama (cần tài khoản Hugging Face được Meta duyệt + token)
→ làm trước bằng LLM judge (`injection.detector: "model"`), đã đo ở §2; thêm Prompt Guard 2 sau khi có quyền tải.

Đã duyệt "theo đề xuất" (2026-11-23): Q2 có — Rule of Two bật sẵn cho agent **mới**, agent cũ không đổi; Q5 — bộ
bình thường của G0 **không** lấy dữ liệu thật từ DB (đủ dùng bộ công khai + câu tự viết, không đưa dữ liệu người
dùng vào repo). Q3: mọi widget có mức sàn Warn cho injection (kể cả widget đang chạy), không tự che PII. Q4: chỉ owner/admin đặt mức tối thiểu; agent cá nhân không bị ảnh hưởng.


- **Q1** Tầng phân loại ở G3: chạy model cục bộ trong worker (Prompt Guard 2 86M ≈ vài trăm MB, CPU ~90 ms;
  miễn phí theo lượt, nặng image) hay gọi LLM judge rẻ (không nặng image, tốn token, gửi nội dung tới provider)?
  Đề xuất: đo cả hai bằng G0 rồi chọn; tiếng Việt cần đo riêng.
- **Q2** Rule of Two bật mặc định cho agent **mới**, còn agent cũ hiện cảnh báo + nút bật? (Đề xuất: có.)
- **Q3** Widget công khai: áp preset chặt cho widget **đang chạy** ngay, hay chỉ widget mới + thông báo chủ agent?
- **Q4** Chính sách cấp org: chỉ owner/admin đặt; agent cá nhân không bị ảnh hưởng?
- **Q5** Dữ liệu cho bộ bình thường của G0: lấy kết quả tool thật đã ẩn danh từ DB (chỉ trong máy dev) — đồng ý?

## 8. Nguồn

- Meta — Agents Rule of Two: https://ai.meta.com/blog/practical-ai-agent-security/ ; bình luận:
  https://simonwillison.net/2025/Nov/2/new-prompt-injection-papers/
- Beurer-Kellner et al., *Design Patterns for Securing LLM Agents against Prompt Injections* (2025):
  https://arxiv.org/abs/2506.08837
- Debenedetti et al., *Defeating Prompt Injections by Design* (CaMeL, 2025): https://arxiv.org/abs/2503.18813
- LlamaFirewall / Prompt Guard 2 (Meta, 2025): https://arxiv.org/abs/2505.03574 ,
  https://huggingface.co/meta-llama/Llama-Prompt-Guard-2-22M
- AgentDojo (ETH Zurich): https://github.com/ethz-spylab/agentdojo
- OWASP Top 10 for LLM Applications 2025 (LLM01 Prompt Injection, LLM02 Sensitive Information Disclosure,
  LLM06 Excessive Agency, LLM07 System Prompt Leakage): https://genai.owasp.org/
- Bộ dữ liệu: https://huggingface.co/datasets/Lakera/gandalf_ignore_instructions ,
  https://huggingface.co/datasets/deepset/prompt-injections
