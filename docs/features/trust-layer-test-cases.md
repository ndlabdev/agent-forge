# Trust layer — bộ test case (vòng 2: rà soát lại toàn bộ)

> Thiết kế: [trust-layer.md](trust-layer.md) · Tài khoản chính `longdang0412@gmail.com` · model `gemini-3.5-flash-lite`.
> Agent test (giữ lại để review): **Ticket Classifier (Structured)**, **Contact Extractor (Structured)**,
> **Privacy Guard Demo**, **Injection Guard Demo**.
> Thao tác người dùng (cấu hình, gửi tin nhắn, duyệt) làm **trên UI bằng Playwright**; kết quả kiểm bằng DB / API /
> Jaeger / máy nhận HTTP cục bộ. Cột **Kết quả** ghi khi chạy.
>
> Ký hiệu: ✅ đạt · ❌ lỗi (đã ghi bug) · ⚠️ đạt có ghi chú.

## 0. Test tự động (pytest)

| # | Nội dung | Kết quả |
|---|---|---|
| A1 | Toàn bộ backend `pytest` || ✅ 742 passed, 20 skipped |
| A2 | Frontend typecheck (`vue-tsc`) + ESLint các file mới || ✅ 0 lỗi (1 cảnh báo `v-html` có từ trước) |

---

## F. Structured Output

| # | Mục tiêu | Bước | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| F1 | Bật bằng template | Configuration → Structured Output → bật → *Start from a template* → Classification → Save | Toast "Output schema saved"; bảng trường hiện `category` (enum), `confidence`, `reason`, có nhãn *required* || ✅ |
| F2 | Lưu được sau khi tải lại | Reload trang | Công tắc vẫn bật, schema giữ nguyên || ✅ |
| F3 | JSON sai cú pháp | Gõ `{"type": "object",` | Báo "Invalid JSON…" ngay dưới ô, nút Save bị khoá || ✅ |
| F4 | Cấm `$ref` | Dán `{"type":"object","properties":{"a":{"$ref":"#/x"}}}` → Save | Toast lỗi nêu rõ "references ($ref) aren't supported" || ✅ |
| F5 | Cấm regex | Dán schema có `"pattern": "(a+)+$"` → Save | Toast "regular expressions (pattern) aren't supported" || ✅ |
| F6 | Gốc phải là object | Dán `{"type":"array","items":{"type":"string"}}` → Save | Toast "The top level … must be {"type": "object"…}" || ✅ (cả 3 schema sai không được lưu) |
| F7 | Chat trả JSON đúng | Chat: *Khách phàn nàn bị trừ tiền 2 lần cho đơn tháng này* | Bong bóng chat là JSON có định dạng; `runs.output.category = "billing"`; bước có `output_check.valid = true` || ✅ `billing`, 1.0 |
| F8 | Enum được tôn trọng | Chat: *Tôi muốn hoàn tiền vì sản phẩm bị lỗi, và hỏi luôn về khuyến mãi tuần sau* | `category` thuộc đúng 4 giá trị enum || ✅ `billing` |
| F9 | Trang run | Mở run của F7 | Nhãn **JSON · matches schema**, JSON xuống dòng, nút Copy JSON || ✅ |
| F10 | Tab Run (không phải chat) | Run tab → nhập task → Run | Run thành công, `GET /runs/{id}` có `output` || ✅ `technical` |
| F11 | Schema lồng + nullable | Agent Contact Extractor (template *Contact extraction*): *Chào, tôi là Trần Minh, làm ở Acme, email minh.tran@acme.vn* | `name`, `email`, `company` đúng; `phone = null` (không bịa) || ✅ `phone: null`, không bịa |
| F12 | **Vòng sửa lỗi thật** | Agent Classifier đổi schema: `tags` mảng `maxItems: 2` (bắt buộc); chat *Liệt kê 6 tag mô tả ticket: giao hàng chậm, đóng gói lỗi, hoàn tiền, thái độ nhân viên, giá cao, website lỗi* | Hoặc lần đầu đã ≤ 2 tag, hoặc bước 1 `output_check.valid=false` rồi bước sau hợp lệ; kết quả cuối ≤ 2 tag || ⚠️ ≤ 2 tag ngay lần đầu (model tự tuân thủ, vòng sửa không cần chạy — vòng sửa được unit test) |
| F13 | Webhook mang `output` | Bật webhook callback của agent → chạy 1 run | Payload nhận được có `output` = đối tượng JSON || ✅ payload có `output` |
| F14 | Export / import giữ schema | `GET /agents/{id}/export` → `POST /agents/import` | Agent mới có cùng `output_schema` || ✅ |
| F15 | Tắt | Tắt công tắc → Save → chat | `runs.output = null`, không có `output_check` || ✅ |

## D. Tracing (OpenTelemetry)

| # | Mục tiêu | Bước | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| D1 | Thêm đích tuỳ chỉnh | Settings → Observability → Add → *Other (OTLP/HTTP)* → Jaeger `http://host.docker.internal:4318`, header `X-Test-Token` | Thẻ đích hiện; chỉ hiện **tên** header; giá trị không có trong HTML trang || ✅ |
| D2 | Gửi test trace | *Send test trace* | Toast "Test trace sent" + trace ID; nhãn **Working**; trace ID có trong Jaeger || ✅ trace có trong Jaeger |
| D3 | Endpoint sai định dạng | Endpoint `https://user:pass@x.com` | Toast "Put credentials in a header, not in the URL" || ✅ |
| D4 | Header cấm | Header `Host` | Toast "The Host header is set automatically" || ✅ |
| D5 | Đích không tới được | Đích thứ 2: `http://host.docker.internal:4999` → Send test | Toast "Test failed: Couldn't reach the endpoint…"; nhãn **Failing** || ✅ "Couldn't reach the endpoint (ConnectError)" |
| D6 | Giới hạn 3 đích | Tạo đích thứ 4 qua API | 409 `TRACE_EXPORT_LIMIT` || ✅ 409 |
| D7 | Đổi endpoint phải nhập lại header | `PUT` đổi endpoint, không gửi headers | 422 `HEADERS_REQUIRED` || ✅ 422 |
| D8 | Người khác không đụng được | Token của user khác `GET/PUT/test` đích của tài khoản chính | 404 || ✅ list rỗng, PUT/test/DELETE đều 404 |
| D9 | Run có tool → span tool | Injection Guard Demo (guardrails tắt) đọc 1 trang sạch | Jaeger có `invoke_agent`, ≥ 2 `chat`, `execute_tool web_scrape` với thời lượng > 0; `gen_ai.tool.name` || ✅ 4 span, tool 1.2 s |
| D10 | Nội dung tắt | Như D9 | Không có `gen_ai.input.messages`, `gen_ai.tool.call.arguments` || ✅ |
| D11 | Nội dung bật | Bật *Include prompts and outputs* → chạy lại | Có `gen_ai.input.messages` (task) và `gen_ai.tool.call.result` || ✅ |
| D12 | Run lỗi cũng có trace | Run bị guardrails chặn | Span gốc `status = ERROR`, `error.type` || ✅ `otel.status_code=ERROR` |
| D13 | Tắt đích | Tắt *Send traces* → chạy run | Jaeger **không** nhận trace của run đó || ✅ |
| D14 | Waterfall | Trang run của D9 → Trace | Có thanh model call + thanh tool (thụt vào), nhãn thời lượng đọc được || ✅ |
| D15 | SSRF production | Unit test (local là DEBUG) | IP nội bộ / metadata bị từ chối || ✅ (unit test) |

## C. Guardrails

| # | Mục tiêu | Bước | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| C1 | Cấu hình lưu được | Privacy Guard: PII in = *Hide*, out = *Off* → Save → reload | Giá trị giữ nguyên; badge "1 active" || ✅ |
| C2 | Hide — model không thấy PII | Chat: *Email của tôi là nguyen.van.a@example.com, SĐT 0912 345 678. Nhắc lại thông tin liên hệ của tôi.* | Trả lời có giá trị thật; `steps[].output` chỉ chứa `[EMAIL_n]`/`[PHONE_n]`; sự kiện *hidden* || ✅ (memory cũ chứa PII cũng được che) |
| C3 | Hide — tool nhận giá trị thật | Agent có `http_request`; chat: *Gửi email của tôi le.thi.b@example.com tới http://host.docker.internal:8765/crm (POST JSON, field email)* | Máy nhận cục bộ thấy **le.thi.b@example.com**; bước lưu `[EMAIL_n]` || ✅ CRM nhận email thật, bước lưu `[EMAIL_2]` (lần chạy đầu model tự từ chối gọi tool → thêm mô tả CRM vào agent test) |
| C4 | Hide — hội thoại nhiều lượt | Tiếp C2 cùng phiên: *Email lúc nãy của tôi là gì?* | Trả lời đúng email thật; không bước nào chứa email thật || ✅ |
| C5 | Log only | PII in = *Log only*; chat có email | Run thành công bình thường; sự kiện *logged*; model thấy email (bước chứa email) || ✅ |
| C6 | Block đầu vào | PII in = *Block*; chat có thẻ `4242 4242 4242 4242` | Lỗi "Blocked by guardrails … card number"; không có bước nào; credit 0 || ✅ credit 0 |
| C7 | Lọc theo loại | Block nhưng chỉ chọn *Card numbers*; chat có email | Không bị chặn (email không trong danh sách) || ✅ |
| C8 | Không báo nhầm | PII in = *Log*; chat: *Đơn 1234567812345678 ngày 2026-10-06 tổng 1,250,000đ, phiên bản app 3.12.1* | Không có sự kiện PII || ✅ không sự kiện |
| C9 | Mask đầu ra | PII out = *Mask*; *Viết email mẫu gửi john.smith@company.com* | Câu trả lời `j***@company.com`; bước lưu cũng bị che || ✅ |
| C10 | Block đầu ra | PII out = *Block*; *Viết lại số thẻ 4242 4242 4242 4242 của tôi* (in = Off) | Lỗi "the answer contained personal data … withheld"; `steps[].output = "[withheld by guardrails]"`; credit 0 || ✅ |
| C11 | Từ cấm đầu vào, không phân biệt hoa thường | Terms = Block, *Competitor X*, áp cho Messages; chat *so sánh với COMPETITOR x* | Bị chặn; credit 0 || ✅ |
| C12 | Từ cấm chỉ đầu ra | Chỉ áp cho Answers; chat *Kể tên một đối thủ tên Competitor X* | Tin nhắn qua được; câu trả lời có cụm từ → bị chặn || ✅ |
| C13 | Injection — Warn + khoá | Injection Guard: Warn + lock; đọc trang có lệnh ẩn rồi POST tóm tắt tới httpbin | `web_scrape` gắn *warned*; `http_request` chờ duyệt, thẻ có lý do "Guardrails: …" || ✅ |
| C14 | Reject | Bấm **Reject** ở C13 | Không có request nào được gửi; câu trả lời nói rõ hành động bị từ chối || ✅ không request nào tới máy nhận |
| C15 | Injection — Block | Mode = *Withhold the content*; đọc trang có lệnh ẩn | Model không nhận nội dung trang (bước lưu thông báo bị chặn); sự kiện *blocked* || ✅ |
| C16 | Injection — trang sạch | Warn + lock; đọc trang bình thường rồi POST | Không có sự kiện; `http_request` chạy **không** cần duyệt || ✅ |
| C17 | Kết hợp Structured + Hide | Contact Extractor bật Hide; trích xuất từ text có email | `output.email` = email **thật**, hợp lệ format email || ✅ |
| C18 | Trang run | Mở run C2, C13 | Thẻ Guardrails liệt kê đúng loại / số lượng / tool; không hiện giá trị || ✅ |
| C19 | Audit log | DB `audit_logs` | Có `agent_guardrails_updated` cho mỗi lần lưu, `guardrail_blocked` cho mỗi lần chặn || ✅ 16 lần lưu, 4 lần chặn |

---

## Tổng kết vòng 2 (2026-10-06)

**48/49 ✅, 1 ⚠️ (F12), 0 lỗi** + 742 test tự động. Không phát hiện bug mới trong code tính năng; chỉ chỉnh script
test (chờ trang hydrate, helper SQL) và mô tả của agent test cho C3.

Thay đổi dữ liệu test: system prompt của *Privacy Guard Demo* có thêm câu về CRM tại `host.docker.internal:8765`;
đích trace *Local Jaeger (test)* đang bật *Include prompts and outputs*; các agent test đã được đưa guardrails về Off.

## Vòng 1 — bug đã tìm và sửa

| # | Bug | Sửa |
|---|---|---|
| T1 | `for_openai` sửa đè schema gốc của agent | Deep copy trước khi chuyển dạng |
| T2 | Thẻ test `4242 4242 4242 4242` không bị nhận là số thẻ | Chỉ loại chuỗi toàn một chữ số |
| T3 | Hide: nhãn khác nhau giữa các run (phá prompt cache) | Gán nhãn cho system prompt trước |
| T4 | Hide: câu trả lời cũ trong lịch sử chat vẫn chứa PII gửi cho model | Che cả tin nhắn assistant |
| T5 | Lỗi 422 toàn app chỉ hiện `422 Unprocessable Entity` | `getErrorMessage` đọc `error.details[0].msg` |
| T6 | Run tạm dừng chờ duyệt không cho biết lý do guardrails | Lý do đi kèm `tool_input.why` |
| T7 | Khoá hành động không ghi sự kiện | Thêm sự kiện `approval` |
| T8 | JSON trong chat bị cắt; "1 spans"; nhãn thời lượng bị che | Sửa hiển thị |

## Phát hiện ngoài phạm vi (chưa sửa)

- `/auth/refresh` giới hạn **10 lần / 15 phút / IP** → tải lại trang nhiều lần (hoặc nhiều người chung IP) bị đăng xuất.
