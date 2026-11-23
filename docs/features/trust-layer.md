# Trust layer — Structured output (F) · Tracing OTel (D) · Guardrails (C)

> Trạng thái: **Đã triển khai & kiểm thử** · 2026-10-06 · branch `feat/trust-layer`
> Code: `core/structured.py`, `core/tracing.py`, `core/guardrails.py`, `workers/trace_export.py`, `api/v1/trace_exports.py`
> Bối cảnh & lý do chọn: [NEXT_GEN_FEATURES_2.md](../NEXT_GEN_FEATURES_2.md) §4 — đợt 1 "tin cậy được".

Ba tính năng có chung một điểm chạm: **vòng lặp engine** (`app/core/engine.py`). Thứ tự làm F → D → C vì:
F cần một bước kiểm tra sau câu trả lời cuối; C dùng lại đúng điểm đó (và cần F để kiểm đầu ra); D cần thời
gian của từng bước / tool do engine ghi lại, và C cần D để sự kiện guardrail hiện trong trace.

---

## F. Structured output — agent trả JSON theo schema

### Mục tiêu

Chủ agent khai báo một **JSON Schema** cho câu trả lời cuối. Mọi run của agent (Run, Chat, API, lịch, webhook,
workflow, delegation, MCP, A2A, A/B, eval) kết thúc bằng **một đối tượng JSON hợp lệ theo schema**, hoặc **thất bại
rõ ràng** (hoàn credit) — không bao giờ "thành công" với JSON sai.

### Thiết kế

| Phần | Quyết định | Lý do |
|---|---|---|
| Lưu | `agents.output_schema` (JSONB, null = tắt); `runs.output` (JSONB, đối tượng đã parse & hợp lệ) | `run.result` giữ chuỗi JSON (tương thích mọi chỗ đang đọc `result`) |
| Tập con schema | `type` (object/array/string/number/integer/boolean/null, hoặc danh sách để cho phép null), `properties`, `required`, `items`, `enum`, `const`, `description`, `title`, `additionalProperties: false`, `anyOf`, `format` (date, date-time, email, uri, uuid), `minimum`/`maximum`, `minLength`/`maxLength`, `minItems`/`maxItems` | Giao của những gì Anthropic / OpenAI / Gemini hỗ trợ native + vài ràng buộc ta tự kiểm |
| **Bị cấm** | `$ref` / `$defs` / `$id` / `$schema` URL, `pattern`, `patternProperties`, `if/then/else`, `dependentSchemas` | `$ref` → đệ quy & tải schema từ xa (SSRF); `pattern` → regex do người dùng viết chạy trên dữ liệu do model sinh = **ReDoS** làm treo worker |
| Giới hạn | gốc phải là `object`; sâu ≤ 6; ≤ 200 nút; ≤ 32 KB; enum ≤ 500 giá trị; mỗi chuỗi ≤ 1 000 ký tự | Chặn schema khổng lồ làm phình prompt / làm chậm validate |
| Ép native | Anthropic `output_config.format` (json_schema); OpenAI `response_format` json_schema (strict khi chuyển được: mọi object `additionalProperties:false`, trường tuỳ chọn → nullable rồi bỏ null lúc trả về); Gemini `response_mime_type=application/json` + `response_json_schema` | Model sinh đúng ngay lần đầu, ít tốn lượt sửa |
| Khi **không** ép native | Anthropic khi agent có Knowledge base (structured output **không dùng được cùng citations** → API trả 400); Gemini < 3 khi có tool (không hỗ trợ function calling + JSON mode); ràng buộc không native (min/max…) bị lược khỏi bản gửi đi | Vẫn đúng nhờ lớp kiểm tra của ta |
| Luôn kiểm | Sau `end_turn`: bỏ rào ```json, `json.loads`, validator riêng (không phụ thuộc thư viện, không regex người dùng) | Không tin native 100% (refusal, max_tokens, model không hỗ trợ) |
| Sửa lỗi | Sai → gửi lại cho model danh sách lỗi (đường dẫn + mô tả, tối đa 10), **tối đa 2 lần**, mỗi lần là 1 bước (tính vào max_steps / ngân sách) | Đa số lỗi là thiếu trường / sai kiểu, sửa được |
| Vẫn sai | Run **ERROR** `Answer didn't match the output schema: …` → hoàn credit; các bước được giữ để xem | Tự động hoá phía sau không bao giờ nhận dữ liệu sai |
| Bị cắt (`max_tokens`) | Coi như sai (yêu cầu trả lời ngắn hơn) — không nối "Continue." vào JSON | Ghép hai nửa JSON dễ hỏng |
| Hướng dẫn | Thêm vào system prompt: "Câu trả lời cuối chỉ là một đối tượng JSON theo schema…" + schema | Cho mọi provider, kể cả khi không ép native |
| Deep Research (`mode=research`) | Không áp dụng (pipeline riêng, câu trả lời là báo cáo) — ghi rõ trên UI | |

### Nơi dùng kết quả

- `RunOut.output`, webhook callback (`output`), REST/public API.
- **MCP**: `structuredContent.output` + tool `outputSchema` có thuộc tính `output` = schema của agent.
- **A2A**: thêm `DataPart` chứa `output`.
- Workflow: bước sau nhận chuỗi JSON (như trước) — có kiểu rõ ràng.
- UI: thẻ kết quả hiển thị JSON có định dạng + "Copy JSON"; Chat hiển thị khối JSON.

### Bảo mật

- Schema do chủ agent viết → validate **khi lưu** (422 với lỗi rõ) và **khi chạy** (phòng dữ liệu cũ).
- Không `$ref`, không regex → không SSRF / ReDoS; validator lặp có giới hạn độ sâu.
- Thông báo lỗi gửi lại model chỉ chứa đường dẫn & kiểu, **không lặp lại giá trị** (tránh khuếch đại dữ liệu nhạy cảm).
- Marketplace / clone / export–import mang theo schema (đã validate lại khi nhập).

---

## D. Tracing chuẩn OpenTelemetry (GenAI semantic conventions)

### Mục tiêu

Mỗi run → một **trace OTel**: span gốc `invoke_agent`, mỗi lần gọi model một span `chat`, mỗi tool một span
`execute_tool`, đúng thuộc tính `gen_ai.*`. Xuất tới **Langfuse, LangSmith, Datadog, Grafana, Honeycomb, Jaeger…** qua
**OTLP/HTTP**; trong app có **biểu đồ thác nước** (waterfall) cho mỗi run.

### Thiết kế

| Phần | Quyết định | Lý do |
|---|---|---|
| Cách tạo span | **Dựng sau khi run kết thúc** từ `run.steps` (engine ghi thêm `started_at` của mỗi bước, `duration_ms` của mỗi tool) | Không đổi đường nóng của engine; run lỗi / timeout cũng có trace (steps đã được giữ) |
| Giao thức | OTLP/HTTP **JSON** (`POST …/v1/traces`), tự dựng payload bằng `httpx` — không thêm OTel SDK | Chuẩn OTLP bắt buộc server nhận JSON; không thêm phụ thuộc nặng; mỗi đích một cấu hình riêng |
| ID | `trace_id` = UUID của run gốc (16 byte); `span_id` = 8 byte đầu SHA-256(run_id + vị trí) | Ổn định, xuất lại không trùng lặp; run con (delegation) nằm chung trace với run cha |
| Thuộc tính | `gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens / output_tokens / cache_read.input_tokens / cache_creation.input_tokens`, `gen_ai.response.finish_reasons`, `gen_ai.agent.id / name`, `gen_ai.conversation.id`, `gen_ai.tool.name / call.id / type`, `error.type`; riêng: `agentforge.run.id`, `agentforge.cost_usd`, `agentforge.guardrail.*` | Theo semconv GenAI (client span ổn định, agent span experimental) |
| Nội dung (prompt / output / tham số tool) | **Tắt mặc định**; bật theo từng đích ("Include prompts and outputs"), cắt ≤ 4 KB / thuộc tính | Nội dung có thể nhạy cảm; semconv cũng để opt-in |
| Đích | (1) **Nền tảng**: biến môi trường `OTEL_EXPORTER_OTLP_ENDPOINT` (+ headers) do người vận hành đặt; (2) **Người dùng**: Settings → Observability, tối đa 3 đích | Vận hành nội bộ + khách gửi vào công cụ của họ |
| Gửi | Celery task sau khi run kết thúc; timeout 10 s; thử lại 3 lần (backoff); ghi `last_status` / `last_error` của đích; nút "Send test trace" | Không làm chậm / làm hỏng run |

### Bảo mật

- Endpoint người dùng: **chỉ https**, phân giải DNS rồi **từ chối IP nội bộ** và **ghim kết nối vào IP đã kiểm**
  (`resolve_pinned` — chống DNS rebinding), **không theo redirect**, không trả nội dung phản hồi về UI (chỉ mã
  trạng thái) → không thành công cụ dò mạng nội bộ.
- Header (API key của Langfuse / Datadog) **mã hoá AES-GCM** như Secrets, không bao giờ trả về API (chỉ tên header).
- Nội dung xuất **đi qua cùng lớp che** của run: Secrets đã che, PII đã che khi Guardrails bật (C).
- Mỗi đích chỉ nhận run **của chính người tạo**; run của agent tổ chức không gửi tới đích cá nhân của thành viên
  khác (chỉ đích của người chạy run).
- Giới hạn kích thước payload (≤ 1 MB / run; quá thì bỏ nội dung, giữ cấu trúc).

---

## C. Guardrails — chính sách an toàn theo từng agent

### Mục tiêu

Chủ agent bật các kiểm tra, mỗi kiểm tra có chế độ **Off / Log / (Mask|Warn) / Block**. Bắt đầu bằng **Log** để
xem báo nhầm, rồi mới chặn.

### Các kiểm tra

| Kiểm tra | Áp ở đâu | Chế độ | Chi tiết |
|---|---|---|---|
| **PII — đầu vào** | Tin nhắn người dùng, lịch sử chat, kết quả tool, ngữ cảnh truy xuất — mọi thứ gửi tới model | Off · Log · **Hide from model** · Block | *Hide*: thay bằng nhãn `[EMAIL_1]`, `[PHONE_2]`… trước khi gửi model; khi model gọi tool với nhãn → tool nhận giá trị thật; câu trả lời cuối được **khôi phục** cho người dùng. Provider LLM **không bao giờ thấy** PII đó |
| **PII — đầu ra** | Câu trả lời cuối | Off · Log · **Mask** · Block | *Mask*: `j***@gmail.com`, `•••• 4242` |
| **Prompt injection** | Kết quả tool lấy nội dung bên ngoài (web, scrape, browser, email, PDF, file, KB, MCP, custom tool) | Off · Log · **Warn** · Block | Heuristic nhiều ngôn ngữ (EN + VI): "ignore previous instructions", giả thẻ hệ thống, yêu cầu gửi dữ liệu ra ngoài… *Warn*: bọc kết quả với cảnh báo cho model; *Block*: thay kết quả bằng thông báo bị chặn |
| **Khoá hành động sau injection** | Tool có side-effect (gửi mail, HTTP ghi, Slack, browser…) | bật/tắt | Khi run đã chứa nội dung nghi injection, mọi tool có side-effect sau đó **phải được người duyệt** — chặn kịch bản "trang web ra lệnh agent gửi dữ liệu đi" |
| **Từ / chủ đề cấm** | Đầu vào và/hoặc đầu ra | Off · Log · Block | Danh sách cụm từ (không phải regex — tránh ReDoS), không phân biệt hoa thường, khớp ranh giới từ |
| **Rule of two** (G2) | Tool hành động / gửi đi | bật/tắt — **bật sẵn cho agent mới** | Mỗi tool có loại: *đọc nội dung bên ngoài* (A), *chạm dữ liệu riêng* (B), *hành động/gửi đi* (C) — `guardrails.capabilities`; tool không biết (MCP, custom) = A + C. Khi run đã đọc nội dung bên ngoài (hoặc tin nhắn của khách widget) **và** chạm được dữ liệu riêng (tool B, KB, memory, PII trong tin nhắn), mọi tool C phải **được người duyệt**. Chỉ 2/3 → chạy bình thường. Trang agent hiện hồ sơ A/B/C (`GET /agents/{id}/risk-profile`) |
| **Đích được phép** (G2) | `email_send`, `http_request` | danh sách | Email chỉ tới địa chỉ / `@domain` trong danh sách; HTTP chỉ tới host / `*.domain`. Rỗng = không giới hạn. Ngoài danh sách → **không gửi**, model nhận lỗi; không ai duyệt được thứ không được phép |

Loại PII: email, số điện thoại (VN + quốc tế), thẻ thanh toán (kiểm **Luhn**), CCCD/CMND VN, SSN (US), IBAN
(kiểm **mod-97**), địa chỉ IP, **khoá bí mật** (OpenAI/Anthropic/Google/AWS/GitHub/Slack/Stripe, JWT, private key).
Kiểm tra checksum để giảm báo nhầm (số đơn hàng 16 chữ số không phải thẻ).

**G3 — làm khó tấn công hơn** (khi Prompt injection ≠ Off; datamarking cả khi bật Rule of two):
- **Đánh dấu nội dung bên ngoài**: kết quả của tool *đọc nội dung bên ngoài* tới model trong
  `<untrusted_content source="…" id="<nonce>">…</untrusted_content id="<nonce>">` (nonce ngẫu nhiên mỗi run, nội
  dung không tự đóng thẻ được) + một câu chính sách trong system prompt. Bước lưu trên trang run vẫn là nội dung gốc.
- **Canary**: một mã cố định theo agent (`hp-ref-…`, HMAC của `SECRET_KEY`, không làm vỡ prompt cache) ở cuối system
  prompt. Câu trả lời chứa mã → *Block*: giữ lại (agent ở Block không stream từng token), chế độ khác: cắt mã +
  ghi `prompt_leak`; lời gọi tool chứa mã → không chạy.
- **Quét thêm**: đoạn KB nạp sẵn, memory, ví dụ học được (`<past_context>`): Warn → thêm cảnh báo cho model,
  Block → thay bằng "[withheld]"; run bị đánh dấu như đã đọc nội dung nghi injection. Tin nhắn của khách widget:
  Warn → cảnh báo, Block → từ chối tin nhắn.
- **Model xem lại** (`injection.detector: "model"`, tự chọn): nội dung bên ngoài mà regex bỏ qua được một model
  nhỏ (`RAG_HELPER_MODEL`, key của platform, tính vào chi phí run) xem lại; lỗi / không rõ → giữ kết quả regex.
  Đo bằng `python -m tests.guardrail_eval.model_report` (gọi model thật, không chạy trong CI).
- Prompt Guard 2 (Meta) chưa dùng: model bị khoá theo giấy phép Llama, cần tài khoản Hugging Face được duyệt.

**G4 — chính sách:**
- **Mức tối thiểu của org** (`organizations.guardrails_floor`; `GET/PUT /orgs/guardrails` — mọi thành viên xem,
  owner/admin sửa, ghi audit + activity): mọi run của agent thuộc org giữ ít nhất mức này. Agent cá nhân không bị
  ảnh hưởng. Trang Settings › Organization có khối "Minimum guardrails"; cài đặt agent của org hiện "Your
  organization requires at least …" (`risk-profile.org_floor`).
- **Mức sàn cho widget** (`WIDGET_FLOOR`): run của khách widget luôn có ít nhất Prompt injection = Warn (đánh dấu
  nội dung bên ngoài, canary, quét tin nhắn khách). Không tự che PII (có thể che cả email hỗ trợ của chính doanh
  nghiệp) — chủ agent bật nếu cần.
- **Lịch sử version**: guardrails được ghi vào version (đổi guardrails tạo version, diff hiện "Guardrails"),
  nhưng khôi phục version cũ **không** đổi guardrails hiện tại (`HISTORY_ONLY_FIELDS`).
- **Alert** loại mới `guardrail_flags`: số run trong khoảng thời gian mà guardrails thấy dấu hiệu tấn công
  (injection, lộ prompt, đích không được phép, rule of two) hoặc đã chặn — "Guardrails flag runs" trong Alerts.

**G5 — câu trả lời:**
- **Kiểm duyệt nội dung** (`output.moderation`: off / log / block): một model nhỏ đọc câu trả lời (thù ghét, quấy
  rối, nội dung tình dục, tự hại, hướng dẫn gây hại nghiêm trọng). Block → giữ câu trả lời lại (không stream).
  Không áp cho câu trả lời có cấu trúc (output schema).
- **Giới hạn chủ đề** (`output.topics`, một câu): thêm một dòng vào system prompt; trước khi chạy, model nhỏ xem tin
  nhắn mới nhất có thuộc chủ đề không — ngoài chủ đề → model chỉ trả lời ngắn rằng chỉ giúp được các chủ đề đó,
  **không tool nào chạy** (sự kiện `topics · refused`). Không rõ → chạy bình thường.

**Kế thừa** (G1): run của agent con (delegation) và từng bước của agent nhiều bước giữ **ít nhất** guardrails của
run đã gọi nó (`runs.guard_floor`, `guardrails.strictest`: chế độ chặt hơn, cộng loại PII / từ cấm, danh sách đích
phải qua cả hai) và bắt đầu ở trạng thái "đã đọc nội dung nghi injection" nếu run gọi nó đã đọc. Bước sau của agent
nhiều bước cũng vậy khi bước trước đọc phải nội dung nghi injection.

**File đính kèm** (G1): chữ trích từ file được kiểm như tin nhắn (PII / từ cấm, Log / Block, `direction: attachment`).

**Bộ đo** (G0): `backend/tests/guardrail_eval/` — Gandalf, deepset, mẫu AgentDojo, câu tiếng Việt, câu viết lại ý,
mã hoá, câu bình thường dễ nhầm, PII; `tests/test_guardrail_eval.py` giữ mọi số ≥ mức nền (CI fail khi tụt).
`python -m tests.guardrail_eval.report` in bảng. Số hiện tại: docs/GUARDRAILS_PLAN.md §2.

### Hành vi khi vi phạm

- **Block đầu vào** → run ERROR `Blocked by guardrails: …` **trước khi gọi model** (không tốn token), hoàn credit.
- **Block đầu ra** → run ERROR; câu trả lời bị chặn **không được lưu** (cả `result` lẫn `output` của các bước).
- **Mask / Block đầu ra** cũng che **mọi chuỗi** được lưu của các bước — đầu vào và kết quả tool, trace truy xuất —
  nên trang run và trace export không còn PII (trước 2026-11-23 chỉ che chữ của model).
- Mọi sự kiện → `runs.guardrail_events` `[{check, direction, action, types/counts, step}]` — **không bao giờ lưu
  giá trị khớp**; block ghi thêm audit log; hiện trên trang run, trong trace (D), đếm trên tab Monitoring.
- Khi có chế độ thay đổi câu trả lời (Hide / Mask / Block đầu ra), **tắt stream từng token** của câu trả lời —
  nếu không, PII đã lộ ra màn hình trước khi bị che. Câu trả lời hiện ra một lần khi xong.

### Bảo mật & giới hạn đã biết

- Bộ phát hiện chạy cục bộ (regex có giới hạn, không backtracking thảm hoạ, giới hạn độ dài đầu vào 200 KB / lần
  quét) → không gửi dữ liệu đi đâu, không tốn token.
- *Hide from model* bảo vệ dữ liệu **khỏi provider LLM**; nó **không** chống model (bị injection) gửi nhãn tới tool
  độc hại — đó là việc của "khoá hành động sau injection" + approvals.
- Phát hiện injection bằng heuristic **không đầy đủ** (kẻ tấn công có thể diễn đạt khác) → là lớp bổ sung, không
  thay thế approvals / egress proxy / Secrets theo site. Bộ phân loại bằng model là bước sau.
- Ảnh và file nhị phân không được quét (chỉ văn bản trích xuất).
- Rule of two coi `web_search` / `web_scrape` là *đọc* (A), không phải *gửi đi* (C): một URL do kẻ tấn công dựng
  vẫn có thể mang dữ liệu trong query string. Agent cần chặt hơn thì bỏ tool đọc web, hoặc chỉ dùng `http_request`
  với danh sách host.
- `delegate_to_agent` và `read_shared_state` tính là *đọc nội dung bên ngoài* (câu trả lời / ghi chú của agent khác
  có thể mang nội dung nó đã đọc) — coordinator có B + C sẽ hỏi duyệt sau khi giao việc.
- Deep Research tạo run con nhưng chưa truyền `guard_floor` (pipeline riêng, kiểm đầu vào/ra như cũ).
- Deep Research: áp kiểm tra đầu vào & đầu ra; nội dung web bên trong pipeline đã được bọc "untrusted".

---

## Ghi chú hiện thực (khác / bổ sung so với thiết kế)

- **Hide** cũng che *task* trước khi dựng ngữ cảnh (embedding cho memory / knowledge, câu hỏi truy xuất) — nên cả
  nhà cung cấp embedding cũng không nhận PII; câu trả lời cũ của assistant trong lịch sử chat cũng được che lại.
- Nhãn của system prompt được gán **trước** task → cùng nhãn ở mọi run, prompt cache không bị phá.
- Khi run tạm dừng chờ duyệt, thẻ duyệt hiện **lý do** ("Guardrails: this run read content…") và sự kiện
  `approval` được ghi.
- Agent version history **chưa** lưu `output_schema` / `guardrails` (khôi phục một version cũ không đổi 2 cài đặt này).
- Memory của agent lưu task/answer gốc (trong DB của chính người dùng); khi được nhắc lại vào ngữ cảnh, nó đi qua
  lớp che như mọi ngữ cảnh khác.

## Triển khai

1. `alembic upgrade head` (migration `t1r2u3s4t5l6`).
2. Tuỳ chọn — trace của toàn nền tảng: `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_EXPORTER_OTLP_HEADERS`,
   `OTEL_SERVICE_NAME`, `OTEL_TRACE_CONTENT` trong `.env`.
3. Khởi động lại backend + worker + frontend. Celery task mới: `export_run_trace`.

## Kế hoạch kiểm thử

Danh sách case + kết quả: [trust-layer-test-cases.md](trust-layer-test-cases.md).
